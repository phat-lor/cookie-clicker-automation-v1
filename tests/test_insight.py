"""The insight cards, checked against what the real game code does."""

import json
import re
import time
from decimal import Decimal
from pathlib import Path

import pytest
from real_game import BROWSER, RealGame

from cookie_clicker_automation_v1 import install
from cookie_clicker_automation_v1.art import find_app

SOURCE = (Path(install.__file__).parent / "mod/insight.js").read_text(encoding="utf-8")
STEPS = ["CURSORS", "GOLDEN", "REINDEER", "WRINKLERS", "BUILDINGS", "UPGRADES", "CLICKED", "OF_EVERYTHING", "GRANDMAS", "KITTENS", "HANDS", "LUMPS", "SPELLS", "HARVESTS"]
INSIDE = [*STEPS, "MILK", "FINGERS", "MICE", "DOUBLES", "EFFECTS", "SEASON_DROPS", "DRAGON_DROPS", "estimate", "clickBoost", "pays", "num", "span", "plain"]
OPENED = SOURCE.replace("return { read };", f"return {{ read, {', '.join(INSIDE)} }};")
KEYS = {"id", "group", "label", "value", "progress", "until", "tone", "help"}
MINIGAMES = ("Farm", "Bank", "Temple", "Wizard tower")

# The clock only moves when a test moves it, and the game's own loop is stopped.
HELPERS = """
window.realNow = Date.now.bind(Date);
window.clock = realNow();
Date.now = () => Math.round(clock);
Game.Loop = () => {};
window.again = () => {
    clock = realNow();
    Game.HardReset(2);
    Game.OnAscend = 0; Game.AscendTimer = 0; Game.ReincarnateTimer = 0; Game.timedout = false; Game.elderWrath = 0;
    Game.baseSeason = Game.season = ''; Game.seasonT = -1; Game.prefs.format = 0;
    Game.killShimmers(); Game.killBuffs(); Game.CalculateGains();
    window.insight = makeInsight();
};
window.frames = count => { for (let i = 0; i < count; i++) { clock += 1000 / 30; Game.Logic(); } };
window.cards = () => Object.fromEntries(insight.read().map(card => [card.id, card]));
window.own = (...names) => names.forEach(name => Game.Upgrades[name].earn());
window.have = amounts => { for (const name in amounts) { Game.Objects[name].getFree(amounts[name]); Game.Objects[name].free = 0; Game.Objects[name].buyFunction(); } };
window.bank = cookies => { Game.cookies = cookies; Game.cookiesEarned = Math.max(Game.cookiesEarned, cookies); };
window.christmas = () => { clock = new Date(new Date(realNow()).getFullYear(), 11, 20, 12).getTime(); Game.baseSeason = Game.season = 'christmas'; Game.killShimmers(); };
"""

MID = """
bank(4.1e7); Game.goldenClicks = 5; Game.goldenClicksLocal = 5; Game.missedGoldenClicks = 1;
have({ Cursor: 62, Grandma: 41, Farm: 33, Mine: 24, Factory: 13, Bank: 7, Temple: 2 });
own('Reinforced index finger', 'Carpal tunnel prevention cream', 'Ambidextrous', 'Thousand fingers', 'Plastic mouse', 'Iron mouse', 'Cheap hoes', 'Plain cookies');
Game.handmadeCookies = 3e6; Game.cookieClicks = 5000; frames(30); bank(4.1e7);
"""
CHRISTMAS = MID + "christmas(); own('A festive hat'); Game.santaLevel = 3; Game.reindeerClicked = 4; new Game.shimmer('reindeer'); Game.CalculateGains();"
FRENZY = MID + "Game.gainBuff('frenzy', 77, 7); Game.gainBuff('click frenzy', 13, 777); Game.CalculateGains();"
GARDEN = MID + """
Game.Objects.Farm.level = 3; Game.lumpsTotal = Game.lumps = 6;
(M => { M.reset(true); M.plot[2][2] = [1, 90]; M.plot[2][3] = [2, 10]; M.plot[3][2] = [3, 60]; M.plot[3][3] = [1, 2]; M.computeBoostPlot(); M.computeEffs(); M.logic(); })(Game.Objects.Farm.minigame);
"""
LATE = """
christmas(); Game.cookiesReset = 3.1e30; Game.prestige = Math.floor(Game.HowMuchPrestige(Game.cookiesReset)); Game.heavenlyChips = 1234; Game.resets = 7;
own('Legacy', 'Heavenly cookies', 'How to bake your dragon', 'Season switcher', 'Golden switch', 'Residual luck', 'Heavenly luck', 'Lasting fortune',
    'Synergies Vol. I', 'Synergies Vol. II', 'Fortune cookies', 'Pet the dragon', 'Sugar baking', 'Elder spice', 'Inspired checklist', 'Get lucky');
for (const me of Game.ObjectsById) { me.getFree(320 - me.id * 12); me.free = 0; me.level = 3 + me.id % 5; me.totalCookies = 1e24 * (20 - me.id); }
for (const me of Object.values(Game.UpgradesById)) if (['', 'cookie'].includes(me.pool) && me.basePrice > 1e5 && me.basePrice < 1e24 && !me.tier) { me.unlocked = 1; if (me.basePrice < 2e22) { me.bought = 1; Game.UpgradesOwned++; } }
own('One mind', 'Communal brainsweep', 'A festive hat', 'A crumbly egg', 'Chicken egg', 'Duck egg'); Game.Unlock(['Turkey egg', 'Skull cookies', 'Fortune #001']);
Game.elderWrath = 2; Game.santaLevel = 9; Game.dragonLevel = 12; Game.dragonAura = 18; Game.reindeerClicked = 48; Game.wrinklersPopped = 47;
Game.goldenClicks = 700; Game.goldenClicksLocal = 91; Game.missedGoldenClicks = 33;
for (const one of Object.values(Game.AchievementsById)) if (one.pool === 'normal' && Game.AchievementsOwned < 340 && !one.won) { one.won = 1; Game.AchievementsOwned++; }
Game.lumpsTotal = 28; Game.lumps = 17; Game.lumpRefill = 9000; Game.computeLumpTimes(); Game.lumpT = clock - 21 * 3600e3; Game.lumpCurrentType = 1;
for (const one of Game.wrinklers.slice(0, 11)) { one.phase = 2; one.close = 1; one.sucked = 3e27; one.hp = 2.1; }
Game.cookiesEarned = 5e30; Game.cookies = 4e28; Game.handmadeCookies = 2e28; Game.cookieClicks = 1e5; Game.CalculateGains();
(M => { M.reset(true); M.plot[2][2] = [1, 90]; M.plot[2][3] = [2, 10]; M.plot[3][2] = [3, 60]; M.computeBoostPlot(); M.computeEffs(); M.harvestsTotal = 95; })(Game.Objects.Farm.minigame);
(M => { M.reset(true); M.goodsById[0].stock = 100; M.goodsById[0].prev = 5; M.goodsById[3].stock = 50; M.goodsById[3].prev = 60; M.profit = -4000; M.brokers = 5; M.goodsById.forEach(good => { good.active = true; }); M.goodsById[7].val = 9; })(Game.Objects.Bank.minigame);
(M => { M.reset(true); M.magic = 12; M.spellsCastTotal = 97; })(Game.Objects['Wizard tower'].minigame);
(M => { M.reset(true); M.slotGod(M.gods.ages, 1); M.swaps = 1; M.swapT = clock - 3600e3; })(Game.Objects.Temple.minigame);
Game.CalculateGains(); Game.RebuildUpgrades();
"""
SITUATIONS = {"fresh": "", "mid": MID, "christmas": CHRISTMAS, "frenzy": FRENZY, "garden": GARDEN, "late": LATE}


@pytest.fixture(scope="module")
def page():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    game = RealGame(0, "x")
    try:
        # Load the minigames once. After a reset they only count again when their building has a level.
        game.js(f"for (const name of {list(MINIGAMES)}) Game.Objects[name].level = 1; Game.LoadMinigames(); 1")
        end = time.time() + 10
        while not game.js(f"{list(MINIGAMES)}.every(name => Game.isMinigameReady(Game.Objects[name]))"):
            assert time.time() < end, "the minigames didn't load"
            time.sleep(0.05)
        game.js(f"{OPENED}\n{HELPERS} 1")
        time.sleep(0.2)  # the game's last own round
        yield game
    finally:
        game.close()


@pytest.fixture
def game(page):
    page.js("again(); 1")
    return page


def cards(game, setup=""):
    game.js(f"{{ {setup} }} 1")
    return game.js("cards()")


def amount(text):
    """The first number in a text, as the game writes numbers."""
    names = ["", "thousand", "million", "billion", "trillion", "quadrillion", "quintillion", "sextillion", "septillion", "octillion", "nonillion", "decillion"]
    number, word = re.search(r"([\d,]+(?:\.\d+)?)(?: ([a-z]+illion))?", text).groups()
    return float(number.replace(",", "")) * 1000 ** names.index(word or "")


def near(value):
    """What the game does, compared with a number that is shown with three digits."""
    return pytest.approx(value, rel=0.006)


# ---- The shape of it


def test_the_file_holds_one_function_and_leaks_nothing(page):
    code = re.sub(r"^\s*//.*\n", "", SOURCE, flags=re.MULTILINE).strip()
    assert code.startswith("function makeInsight() {") and code.endswith("\n}")
    assert page.js(f"""(() => {{
        const before = Object.getOwnPropertyNames(window).length;
        const part = new Function({json.dumps(SOURCE)} + '; return makeInsight()')();
        part.read();
        return [Object.keys(part).join(), Object.getOwnPropertyNames(window).length - before];
    }})()""") == ["read", 0]


@pytest.mark.parametrize("situation", SITUATIONS)
def test_cards_follow_the_contract(game, situation):
    game.js(f"{{ {SITUATIONS[situation]} }} 1")
    found = game.js("insight.read()")
    assert len(found) >= {"fresh": 2, "mid": 10, "christmas": 14, "frenzy": 13, "garden": 16, "late": 38}[situation]
    assert len({c["id"] for c in found}) == len(found)
    groups = [c["group"] for c in found]
    assert [g for i, g in enumerate(groups) if i == 0 or groups[i - 1] != g] == list(dict.fromkeys(groups)), "groups stay together"
    for card in found:
        assert set(card) == KEYS and re.fullmatch(r"[a-z0-9_]+", card["id"]), card
        assert 1 <= len(card["label"]) <= 26 and 1 <= len(card["value"]) <= 26 and 1 <= len(card["help"]) <= 125, card
        assert card["progress"] is None or 0 <= card["progress"] <= 1, card
        assert card["until"] is None or (isinstance(card["until"], int) and card["until"] >= 0), card
        assert card["tone"] in ("good", "wait", "warn", None), card
        assert not re.search(r"[<>&]|NaN|undefined", card["label"] + card["value"] + card["help"]), card


def test_tables_match_the_games_source(page):
    """Every name exists, and every number is the one at which the game hands it out."""
    source = "".join((find_app() / "src" / name).read_text(encoding="utf-8") for name in ("main.js", "minigameGarden.js", "minigameGrimoire.js"))
    tables = page.js("(({ read, estimate, clickBoost, pays, num, span, plain, ...rest }) => rest)(makeInsight())")
    milk = [[at / 25 if at != 13 else 0.5, *names] for at, *names in tables.pop("MILK")]
    for table in [milk] + [tables[name] for name in STEPS]:
        for at, *names in table:
            for name in filter(None, names):
                quoted = re.escape(name.replace("'", "\\'"))
                number = re.escape(f"{Decimal(repr(at)).normalize():f}")
                assert re.search(rf">={number}\) ?(?:\{{?Game\.Win\('[^;]*?'\);)?\{{?Game\.(?:Win|Unlock)\(\[?'{quoted}'", source), (at, name)
    names = page.js("[Object.keys(Game.Upgrades), Object.values(Game.goldenCookieBuildingBuffs).flat()]")
    for upgrade in [*tables["MICE"], *tables["DOUBLES"], *tables["FINGERS"], *tables["DRAGON_DROPS"]]:
        assert upgrade in names[0], upgrade
    for effect in tables["EFFECTS"]:
        assert re.search(rf"name:'{re.escape(effect.replace(chr(39), chr(92) + chr(39)))}'", source), effect
    for finger, factor in tables["FINGERS"].items():
        assert re.search(rf"Game\.Has\('{finger}'\)\) add\*=\s*{factor};", source), finger
    assert all(page.js(f"Array.isArray(Game.{drops[2]})") for drops in tables["SEASON_DROPS"])


# ---- Reading changes nothing

SNAPSHOT = """
window.snapshot = () => {
    // Everything that can be reached from the game's objects, written down in the order it is found.
    const seen = new Map(), out = [], todo = [Game, ...Object.values(Game.Objects).map(me => me.minigame).filter(Boolean)];
    const say = value => {
        if (value === null || typeof value !== 'object' && typeof value !== 'function') return Object.is(value, -0) ? '-0' : typeof value + String(value);
        if (!seen.has(value)) { seen.set(value, seen.size); if (!(value instanceof Node) && value !== window) todo.push(value); }
        return '#' + seen.get(value);
    };
    todo.forEach(say);
    for (let i = 0; i < todo.length; i++) if (todo.indexOf(todo[i]) === i || i < 5) {
        const thing = todo[i];
        for (const key of Object.getOwnPropertyNames(thing)) {
            const field = Object.getOwnPropertyDescriptor(thing, key);
            out.push(key + '=' + ('value' in field ? say(field.value) : 'computed'));
        }
    }
    return out;
};
window.outside = () => JSON.stringify([document.documentElement.outerHTML, Object.entries(localStorage), document.title, document.cookie, Object.getOwnPropertyNames(window)
    .filter(name => name !== 'clock' && name !== 'event').map(name => { const value = window[name]; return name + (Object(value) === value ? '' : '=' + String(value)); })]);
"""

# Every function of the game that reading may call. Each was read in the source: they only look things up and return a value.
HARMLESS = {
    "Game.Has", "Game.HasUnlocked", "Game.HasAchiev", "Game.hasBuff", "Game.hasGod", "Game.hasAura", "Game.auraMult", "Game.eff", "Game.canLumps",
    "Game.isMinigameReady", "Game.modifyBuildingPrice", "Game.HowMuchPrestige", "Game.HowManyCookiesReset", "Game.getWrinklersMax", "Game.getPledgeDuration",
    "Game.GetHowManyEggs", "Game.CountsAsAchievementOwned", "Game.CountsAsUpgradeOwned",
    "building.getPrice", "building.getSumPrice", "upgrade.getPrice", "upgrade.priceFunc", "upgrade.isVaulted", "shimmer.spawnConditions",
    "shimmer.getMinTime", "shimmer.getMaxTime", "shimmer.getTimeMod",
    "dragon.cost", "dragon.costStr", "minigame.isTileUnlocked", "minigame.getSpellCost", "minigame.getFailChance", "minigame.getRestingVal", "minigame.getGoodMaxStock",
    "spell.failFunc", "Beautify", "LBeautify", "loc", "parseLoc", "locPlur", "replaceAll", "escapeRegExp", "SimpleBeautify",
}


@pytest.mark.parametrize("situation", SITUATIONS)
def test_reading_changes_nothing(game, situation):
    """The whole state of the game, its save, the page and the dice are the same before and after many reads."""
    game.js(f"{{ {SITUATIONS[situation]} }} {SNAPSHOT} 1")
    result = game.js("""(() => {
        let rolled = 0;
        const dice = Math.random, seed = Math.seedrandom, time = clock;
        Math.random = () => { rolled++; return dice(); };
        Math.seedrandom = (...how) => { rolled++; return seed(...how); };
        try {
            const save = Game.WriteSave(2), before = snapshot(), page = outside();
            let most = 0;
            for (let i = 0; i < 400; i++) { clock = time + i * 7300; most = Math.max(most, insight.read().length); }
            clock = time;
            const after = snapshot(), changed = before.findIndex((line, i) => line !== after[i]);
            return { size: before.length, most, rolled, changed: changed < 0 ? '' : before[changed] + ' became ' + after[changed],
                     same: before.length === after.length, page: page === outside(), save: save === Game.WriteSave(2) };
        } finally { Math.random = dice; Math.seedrandom = seed; clock = time; }
    })()""")
    assert result.pop("size") > 30_000 and result.pop("most") > 1
    assert result == {"rolled": 0, "changed": "", "same": True, "page": True, "save": True}


def test_only_harmless_functions_are_called(game):
    """Watch every function of the game while reading in all situations."""
    called = set()
    for setup in [*SITUATIONS.values(), LATE + "Game.OnAscend = 1; Game.BuildAscendTree();", LATE + "Game.gainBuff('cursed finger', 9, 9); Game.pledgeT = 90;"]:
        game.js(f"again(); {{ {setup} }} 1")
        called |= set(game.js("""(() => {
            const called = new Set(), undo = [], minigames = Object.values(Game.Objects).map(me => me.minigame).filter(Boolean);
            const { Upgrade, Achievement, shimmer } = Game;
            const watch = (owner, label) => { for (const name of Object.getOwnPropertyNames(owner)) {
                const real = owner[name];
                if (typeof real !== 'function' || String(real).includes('[native code]') || name === 'constructor') continue;
                owner[name] = function (...given) { called.add(label + name); return real.apply(this, given); };
                undo.push(() => { owner[name] = real; });
            } };
            const reader = makeInsight();
            watch(Game, 'Game.'); watch(window, ''); watch(Upgrade.prototype, 'upgrade.'); watch(Achievement.prototype, 'achievement.'); watch(shimmer.prototype, 'shimmer.');
            Object.values(Game.Objects).forEach(me => watch(me, 'building.')); Object.values(Game.Upgrades).forEach(one => watch(one, 'upgrade.'));
            Object.values(Game.shimmerTypes).forEach(one => watch(one, 'shimmer.')); Game.dragonLevels.forEach(one => watch(one, 'dragon.'));
            minigames.forEach(M => { watch(M, 'minigame.'); Object.values(M.spells || {}).forEach(one => watch(one, 'spell.')); });
            try { for (let i = 0; i < 3; i++) reader.read(); } finally { undo.forEach(back => back()); }
            return [...called];
        })()"""))
    assert {"upgrade.getPrice", "building.getSumPrice", "Game.auraMult"} <= called <= HARMLESS, sorted(called - HARMLESS)


def test_every_call_in_the_code_is_a_harmless_one():
    """Also the calls that the situations above never get to."""
    code = re.sub(r"//.*", "", SOURCE)
    for owner, label in (("Game", "Game."), ("M", "minigame."), ("me", "building."), ("level", "dragon."), ("type", "shimmer.")):
        calls = {label + name for name in re.findall(rf"(?<![\w.]){owner}\.(\w+)\(", code)}
        assert calls and calls <= HARMLESS, calls - HARMLESS


def test_the_snapshot_would_notice(game):
    game.js(f"{{ {LATE} }} {SNAPSHOT} 1")
    for change in ("Game.shimmerTypes.golden.time++", "Game.Achievements['Elder'].won ^= 1", "Game.Objects.Temple.minigame.swaps++",
                   "Game.Objects.Farm.minigame.plot[0][0][1]++", "Game.wrinklers[3].hp -= 0.1", "Game.recalculateGains ^= 1"):
        assert game.js(f"(() => {{ const before = snapshot().join(); {change}; return before !== snapshot().join(); }})()"), change


@pytest.mark.parametrize("situation", ["christmas", "frenzy", "late"])
def test_the_game_goes_the_same_way_with_and_without_reading(game, situation):
    """Two minutes from the same save with the same dice, with and without a read every second."""
    game.js(f"{{ {SITUATIONS[situation]} }} window.saved = Game.WriteSave(1); 1")
    ends = game.js("""['warm up', false, true, false, true].map(reading => {
        const dice = Math.random, start = clock;
        let state = 12345;
        Math.random = () => { state = (state * 1103515245 + 12345) % 2147483648; return state / 2147483648; };
        try {
            Game.LoadSave(saved);
            Game.T = 0; Game.lumpT = start - 1000;
            for (let second = 0; second < 120; second++) {
                if (reading === true) insight.read();
                frames(30);
                if (second % 3 === 0) { clock += 100; Game.ClickCookie(0); }
            }
            return Game.WriteSave(2) + state + JSON.stringify([Game.shimmerTypes.golden.time, Game.shimmers.length, Game.particles.length]);
        } finally { Math.random = dice; clock = start; }
    })""")
    assert len(ends[1]) > 1000 and len(set(ends[1:])) == 1


# ---- Now


@pytest.mark.parametrize("setup", [MID, LATE + "own('Trillion fingers', 'Quadrillion fingers', 'Unshackled cursors', 'Titanium mouse', 'Fortune #104', 'Halo gloves', 'Aura gloves', 'Dragon claw');"])
def test_effects_and_their_product(game, setup):
    """The combined numbers are what the game itself bakes and pays with and without the effects."""
    plain = game.js(f"{{ {setup} }} Game.killBuffs(); Game.CalculateGains(); [Game.cookiesPs, Game.computedMouseCps]")
    game.js("Game.gainBuff('frenzy', 77, 7); Game.gainBuff('building buff', 30, 2.5, 2); Game.gainBuff('click frenzy', 13, 777); Game.CalculateGains(); 1")
    boosted, found = game.js("[Game.cookiesPs, Game.computedMouseCps]"), game.js("cards()")
    assert [found["now_frenzy"][k] for k in ("label", "value", "until", "tone")] == ["Frenzy", "production x7", 77, "good"]
    assert found["now_click_frenzy"]["value"] == "clicks x777" and found["now_click_frenzy"]["until"] == 13
    production, clicks = re.fullmatch(r"x([\d.,]+), clicks x([\d.,]+)", found["now_together"]["value"]).groups()
    assert amount(production) == near(boosted[0] / plain[0]) == near(17.5)
    assert amount(clicks) == near(boosted[1] / plain[1]) and amount(clicks) <= 777 * 17.5
    game.js("frames(30 * 5); 1")
    assert game.js("cards()['now_click_frenzy'].until") == 8


def test_bad_effects_look_bad(game):
    found = cards(game, MID + "Game.gainBuff('clot', 66, 0.5); Game.gainBuff('cursed finger', 10, 5e6); Game.CalculateGains();")
    assert found["now_clot"]["tone"] == "warn" and found["now_clot"]["value"] == "production x0.5"
    assert "5 million" in found["now_cursed_finger"]["help"] and game.js("Game.computedMouseCps") == 5e6
    assert found["now_together"]["value"] == "production x0"


def test_this_minute_against_the_usual(game):
    game.js("""window.live = (seconds, each, clicks) => { let last = null; for (let i = 0; i < seconds; i++) { clock += 1000; Game.cookiesEarned += each; Game.cookieClicks += clicks; last = cards(); } return last; }; 1""")
    early = game.js("live(50, 100, 5)")
    assert "now_income" not in early and "now_clicks" not in early
    first = game.js("live(20, 100, 5)")
    assert first["now_income"]["value"] == "6,000" and first["now_clicks"]["value"] == "300"
    calm = game.js("live(600, 100, 5)")
    assert calm["now_income"]["value"] == "x1 the usual" and calm["now_clicks"]["value"] == "300 (usually 300)"
    busy = game.js("live(65, 300, 8)")
    assert float(busy["now_income"]["value"].split()[0][1:]) == pytest.approx(3, rel=0.02) and busy["now_income"]["tone"] == "good"
    here, before = map(amount, busy["now_income"]["help"].split(", against "))
    assert here == 18000 and before == pytest.approx(6000, rel=0.02) and busy["now_clicks"]["value"].startswith("480 (usually 30")
    assert game.js("clock += 100000; 'now_income' in cards()") is False, "a break starts over"


def test_another_run_starts_over(game):
    game.js("for (let i = 0; i < 200; i++) { clock += 1000; Game.cookiesEarned += 100; cards(); } 1")
    assert "now_income" in game.js("cards()")
    game.js("Game.Reset(); 1")
    assert "now_income" not in game.js("cards()")


def test_research_and_pledge(game):
    found = cards(game, "have({ Grandma: 5 }); Game.SetResearch('Designer cocoa beans'); own('Elder Pledge');")
    assert found["now_research"]["until"] == found["now_pledge"]["until"] == 1800
    assert "cocoa" not in json.dumps(found), "what research brings is a surprise"


# ---- Golden cookies


@pytest.mark.parametrize("kind, setup, extra", [
    ("golden", "Game.goldenClicks = 30; own('Lucky day', 'Serendipity');", "golden_next"),
    ("reindeer", "christmas(); Game.reindeerClicked = 1; own('Reindeer baking grounds');", "golden_reindeer"),
])
def test_waiting_times_match_the_games_own_dice(game, kind, setup, extra):
    """Let the game's own code bring 1500 golden cookies or reindeer and compare the waits with what the card says."""
    game.js(f"{{ {setup} Game.killShimmers(); }} 1")
    card = game.js(f"cards()['{extra}']")
    waits = game.js(f"""(() => {{
        const type = Game.shimmerTypes['{kind}'], waits = [];
        for (let i = 0; i < 1500; i++) {{
            type.time = type.minTime - 5;  // nothing comes before that, see below
            while (!type.spawned) Game.updateShimmers();
            waits.push(type.time / 30);
            Game.killShimmers();
        }}
        return waits.sort((a, b) => a - b);
    }})()""")
    earliest, half, nearly_all = [int(m or 0) * 60 + int(s or 0) for m, s in re.findall(r"(?:(\d+) min)? ?(?:(\d+) s)?(?= of|,|\.$)", card["help"]) if m or s]
    assert card["value"] == "not yet" and card["until"] == earliest
    assert waits[0] > earliest and waits[0] < earliest * 1.3
    assert waits[750] == pytest.approx(half, rel=0.02) and waits[1485] == pytest.approx(nearly_all, rel=0.03)
    # Inside the window the countdown runs to the time by which 99 in 100 have come.
    inside = game.js(f"Game.shimmerTypes['{kind}'].time = Game.shimmerTypes['{kind}'].minTime + 90; cards()['{extra}']")
    assert inside["value"] == "any moment" and inside["until"] == pytest.approx(nearly_all - earliest - 3, abs=2)
    assert game.js(f"Game.shimmerTypes['{kind}'].time = Game.shimmerTypes['{kind}'].maxTime - 9; cards()['{extra}'].until") is None


def test_nothing_comes_before_the_window(game):
    assert game.js("""(() => {
        own('Lucky day', 'Serendipity', 'Heavenly luck'); Game.goldenClicks = 1; Game.killShimmers();
        const type = Game.shimmerTypes.golden, until = cards()['golden_next'].until;
        for (let round = 0; round < 40; round++) { type.time = 0; for (let i = 0; i < (until - 1) * 30; i++) Game.updateShimmers(); if (type.spawned) return 'too early'; }
        return 'never';
    })()""") == "never"


def test_cookies_on_the_screen(game):
    found = cards(game, MID + "new Game.shimmer('golden', { noWrath: true });")
    assert found["golden_next"]["label"] == "Golden cookie" and found["golden_next"]["value"] == "on screen" and found["golden_next"]["until"] == 13
    life = game.js("frames(30 * 4); [cards()['golden_next'].until, Game.shimmers[0].life / 30]")
    assert life[0] == 9 and life[1] == pytest.approx(9, abs=0.1)
    game.js("new Game.shimmer('golden', { wrath: true }); 1")
    assert game.js("cards()['golden_next'].value") == "2 on screen"
    wrath = game.js("Game.shimmers[0].die(); cards()['golden_next']")
    assert wrath["label"] == "Wrath cookie" and wrath["tone"] == "warn"
    # The little ones of a cookie storm don't count.
    game.js("Game.killShimmers(); new Game.shimmer('golden', { type: 'cookie storm drop' }, 1); 1")
    assert game.js("cards()['golden_next'].value") == "not yet"


def test_a_missed_reindeer_still_starts_the_timer(game):
    """The game doesn't count the ones that got away, so the timer can't wait for the first catch."""
    assert "golden_reindeer" not in cards(game, "christmas();"), "no spoilers before the first one"
    assert cards(game, "new Game.shimmer('reindeer'); Game.shimmers[0].spawnLead = 1;")["golden_reindeer"]["value"] == "on screen"
    gone = cards(game, "for (let i = 0; i < 5; i++) { frames(30); cards(); }")["golden_reindeer"]
    assert game.js("[Game.shimmers.length, Game.reindeerClicked]") == [0, 0]
    assert gone["label"] == "Next reindeer" and gone["value"] == "not yet" and 170 < gone["until"] <= 180


@pytest.mark.parametrize("fill", [0.2, 0.99, 1.0, 3.0])
@pytest.mark.parametrize("frenzy", [False, True])
def test_a_full_bank_is_what_a_full_lucky_needs(game, fill, frenzy):
    game.js(f"{{ {MID} own('Dragon fang'); Game.CalculateGains(); bank({fill} * 6000 * Game.unbuffedCps); }} 1")
    if frenzy:
        game.js("Game.gainBuff('frenzy', 77, 7); Game.CalculateGains(); 1")
    card = game.js("cards()['golden_bank']")
    now, most = [amount(part) for part in re.search(r"now (.*), at most (.*)\.", card["help"]).groups()]
    full = game.js("1.03 * 900 * Game.cookiesPs + 13")
    paid = game.js("""(() => { const before = Game.cookies; new Game.shimmer('golden', { noWrath: true, type: 'multiply cookies' }).pop(); return Game.cookies - before; })()""")
    assert paid == near(now) and full == near(most)
    assert (card["value"] == "full") is (fill >= 1) and card["progress"] == pytest.approx(min(1, fill))
    if not frenzy:
        assert (paid == pytest.approx(full)) is (fill >= 1)


def test_the_bank_for_a_lucky_in_a_frenzy(game):
    game.js(f"{{ {MID} bank(42000 * Game.unbuffedCps); }} 1")
    assert game.js("cards()['golden_bank_frenzy'].value") == "full"
    paid, full = game.js("""(() => { Game.gainBuff('frenzy', 77, 7); Game.CalculateGains(); const before = Game.cookies;
        new Game.shimmer('golden', { noWrath: true, type: 'multiply cookies' }).pop(); return [Game.cookies - before, 900 * Game.cookiesPs + 13]; })()""")
    assert paid == pytest.approx(full)
    assert game.js("bank(41000 * Game.unbuffedCps); Game.cookies = 41000 * Game.unbuffedCps; cards()['golden_bank_frenzy'].value").startswith("97% of ")


def test_golden_switch_and_tally(game):
    found = cards(game, MID)
    assert found["golden_tally"]["value"] == "5, missed 1" and found["golden_tally"]["help"].startswith("83% ")
    game.js("own('Golden switch [off]'); Game.CalculateGains(); 1")
    off = game.js("cards()")
    assert off["golden_next"]["value"] == "on, none will come" and "golden_bank" not in off


# ---- Goals


def test_building_goals_cost_and_unlock_what_they_say(game):
    """Buy exactly what the first goal asks for, with exactly the cookies it asks for."""
    for _ in range(12):
        game.js("Game.cookies = 1e4; 1") if game.js("Game.BuildingsOwned") else game.js(f"{{ {MID} }} 1")
        card = game.js("cards()['goal_building']")
        count, name = card["label"].split(" ", 1)
        before = game.js(f"""(() => {{
            const me = Object.values(Game.Objects).find(one => one.plural === '{name}'), missing = {count} - me.amount;
            window.goal = me; window.missing = missing; window.price = me.getSumPrice(missing);
            Game.cookies = price * 1.001 + missing;
            return [missing, price, me.amount / {count}];
        }})()""")
        assert card["value"].startswith(f"{before[0]:,} more for ") and amount(card["value"].split(" for ")[1]) == near(before[1])
        assert card["progress"] == pytest.approx(before[2])
        unlocked = """(() => [Object.values(Game.Upgrades).filter(one => one.unlocked).length, Object.values(goal.tieredAchievs).filter(one => one.won).length
            + Object.values(Game.Achievements).filter(one => one.won && /cursor/.test(one.desc)).length])()"""
        start = game.js(unlocked)
        game.js("goal.buy(missing - 1 || 0.1); 1") if before[0] > 1 else None
        almost = game.js(unlocked)
        game.js("goal.buy(1); 1")
        done = game.js(unlocked)
        assert almost == start, "nothing on the way there"
        assert game.js("goal.amount") == int(count) and 0 <= game.js("Game.cookies") <= before[1] * 0.001 + 2 * before[0] + 1
        gives = card["help"]
        assert (done[0] > almost[0]) is ("upgrade" in gives) and (done[1] > almost[1]) is ("achievement" in gives), (card, almost, done)


def test_estimates_match_the_games_prices(game):
    worst = game.js(f"""{{ {MID} own('Season savings', "Santa's dominion"); Game.Objects.Farm.free = 40; Game.Objects.Cursor.free = 10; }}
        Game.gainBuff('pixie luck', 60, 2);
        (part => {{ part.read(); return Math.max(...Object.values(Game.Objects).flatMap(me => [1, 9, 77].map(n => Math.abs(part.estimate(me, n) / me.getSumPrice(n) - 1)))); }})(makeInsight())""")
    assert worst < 0.01


def test_upgrade_goals(game):
    game.js(f"{{ {MID} }} 1")
    found = game.js("cards()")
    bought, offered = map(int, re.fullmatch(r"(\d+) of (\d+) on sale", found["goal_upgrades"]["value"]).groups())
    # Buy from the cheapest up, like the card says.
    done = game.js("""(() => { let count = 0; Game.cookies = 4.1e7;
        for (const one of Game.UpgradesInStore.slice()) if (one.pool !== 'toggle' && one.getPrice() <= Game.cookies) { one.buy(1); count += one.bought; } else if (one.pool !== 'toggle') break;
        return count; })()""")
    assert done == bought < offered
    waiting = cards(game, "Game.cookies = 1000;")["goal_upgrade"]
    price = game.js(f"Object.values(Game.Upgrades).filter(one => one.dname.startsWith({json.dumps(waiting['label'].rstrip('…'))})).map(one => one.getPrice())[0]")
    assert amount(waiting["value"]) == near(price - 1000) and waiting["progress"] == pytest.approx(1000 / price)


def test_the_vault_and_switches_are_left_out(game):
    game.js("have({ Cursor: 1 }); bank(1e30); own('Inspired checklist', 'Season switcher'); Game.Unlock(['Lucky day', 'Festive biscuit', 'One mind']); Game.RebuildUpgrades(); 1")
    assert "Lucky day" in game.js("cards()['goal_upgrades'].help")
    text = game.js("Game.Upgrades['Lucky day'].vault(); JSON.stringify(cards())")
    assert "Lucky day" not in text and "Festive biscuit" not in text and "One mind" not in text


@pytest.mark.parametrize("setup, label, value", [
    ("bank(9.99e5); have({ Farm: 10 }); Game.CalculateGains();", "Bake 1 million", "1,000 to go"),
    ("Game.goldenClicks = 5; own('Lucky day', 'Serendipity'); Game.killShimmers();", "7 golden cookies", "2 to go"),
    ("christmas(); Game.reindeerClicked = 48;", "50 reindeer caught", "2 to go"),
    ("Game.wrinklersPopped = 45;", "50 wrinklers popped", "5 to go"),
    ("have({ Farm: 97 }); bank(1e30);", "100 buildings", "3 to go"),
    ("have({ Cursor: 400, Grandma: 370 }); bank(1e60);", "777 cursors and grandmas", "7 to go"),
    ("have({ Grandma: 1 }); own(...Game.GrandmaSynergies.slice(0, 5));", "7 kinds of grandma", "2 to go"),
    ("own(...Game.UpgradesByPool.kitten.slice(0, 9).map(one => one.name));", "10 kitten upgrades", "1 to go"),
])
def test_achievement_goals(game, setup, label, value):
    found = cards(game, setup)
    match = [c for id, c in found.items() if id.startswith("goal_next") and c["label"] == label]
    assert match and match[0]["value"] == value, found


@pytest.mark.parametrize("setup, label", [
    ("Game.wrinklersPopped = 45;", "50 wrinklers popped"),
    ("have({ Grandma: 1 }); own(...Game.GrandmaSynergies.slice(0, 5));", "7 kinds of grandma"),
    ("own(...Game.UpgradesByPool.kitten.slice(0, 9).map(one => one.name));", "10 kitten upgrades"),
    ("have({ Farm: 9 }); Game.Objects.Farm.level = 1; Game.Objects.Farm.minigame.harvestsTotal = 95;", "100 plants harvested"),
    ("have({ 'Wizard tower': 9 }); Game.Objects['Wizard tower'].level = 1; Game.Objects['Wizard tower'].minigame.spellsCastTotal = 98;", "99 spells cast"),
])
def test_no_countdown_for_what_nobody_can_time(game, setup, label):
    """How soon these come is up to the player, so a time would be made up."""
    found = cards(game, setup)
    assert [c["until"] for id, c in found.items() if id.startswith("goal_next") and c["label"] == label] == [None], found


def test_a_cookie_chain_does_not_rush_the_goals(game):
    game.js("bank(2e6); Game.goldenClicks = 5; Game.shimmerTypes.golden.time = 0; 1")

    def goal():
        return next(c["until"] for c in game.js("insight.read()") if c["label"] == "7 golden cookies")

    before = goal()
    chain = game.js("((type) => { type.chain = 3; new Game.shimmer('golden', { noWrath: true }).die(); type.minTime = type.maxTime = 90; type.time = 30; return cards()['golden_next']; })(Game.shimmerTypes.golden)")
    assert chain["label"] == "Cookie chain" and chain["until"] == 2 and chain["tone"] == "good"
    assert next(c["help"] for c in game.js("insight.read()") if c["label"] == "7 golden cookies").endswith("The time is an average.")
    assert before == pytest.approx(2 * 449, abs=10) and goal() == pytest.approx(before, abs=5)
    assert game.js("Game.shimmerTypes.golden.chain") == 3


def test_goals_by_hand_need_clicking(game):
    game.js("bank(2e6); Game.handmadeCookies = 90000; Game.Win('Clicktastic'); Game.Unlock('Plastic mouse'); insight = makeInsight(); 1")
    game.js("for (let i = 0; i < 30; i++) { clock += 1000; Game.handmadeCookies += 50; Game.cookieClicks += 5; cards(); } 1")
    goal = game.js("cards()['goal_next']")
    assert goal["label"] == "100,000 by clicking" and goal["value"] == "8,500 to go" and goal["until"] == pytest.approx(170, abs=2)
    assert goal["help"] == "Unlocks an upgrade and an achievement."


def test_next_milk_upgrade(game):
    game.js("for (const one of Object.values(Game.AchievementsById).slice(0, 47)) { one.won = 1; Game.AchievementsOwned++; } Game.Unlock(['Kitten helpers', 'Kitten workers']); 1")
    assert game.js("cards()['goal_milk'].value") == "3 achievements off"
    game.js("Game.AchievementsOwned = 50; frames(1); 1")
    assert game.js("Game.Upgrades['Kitten engineers'].unlocked") == 1 and "goal_milk" not in game.js("cards()")


# ---- Ascension


@pytest.mark.parametrize("before, now", [(0, 4.9e19), (4.9e19, 9e20), (1e30, 1e30), (0, 5e11)])
def test_prestige_is_what_ascending_gives(game, before, now):
    game.js(f"have({{ Farm: 50 }}); Game.cookiesReset = {before}; Game.prestige = Math.floor(Game.HowMuchPrestige({before})); Game.heavenlyChips = 7; bank({now}); Game.CalculateGains(); 1")
    card = game.js("cards()['ascend_gain']")
    gained, chips = game.js("(() => { const had = Game.prestige; Game.EarnHeavenlyChips(Game.cookiesEarned, true); return [Game.prestige - had, Game.heavenlyChips]; })()")
    if gained:
        assert amount(card["value"]) == near(gained) and amount(card["help"].split("get ")[1]) == near(chips)
    else:
        assert card["value"] == "nothing yet"


def test_the_next_level_is_where_the_game_puts_it(game):
    game.js("have({ Farm: 60 }); own('Cheap hoes', 'Fertilizer'); bank(9.99995e11); Game.CalculateGains(); 1")
    card = game.js("cards()['ascend_next']")
    assert card["label"] == "Prestige 1" and amount(card["value"]) == near(5e6)
    seconds = game.js("""(() => { let seconds = 0; while (Game.HowMuchPrestige(Game.cookiesEarned) < 1) { Game.Earn(Game.cookiesPs); seconds++; } return seconds; })()""")
    assert card["until"] == pytest.approx(seconds, rel=0.01)


def test_fast_levels_have_a_round_target_that_stays_put(game):
    """At 40 levels a minute the card counts down to a round number, and the game agrees when it is reached."""
    game.js("have({ Farm: 60 }); Game.CalculateGains(); bank(Game.HowManyCookiesReset(100012.5)); window.each = Game.HowManyCookiesReset(100013) - Game.HowManyCookiesReset(100012); 1")
    first, *seen = game.js("""(() => { const seen = []; insight = makeInsight();
        for (let i = 0; i < 400; i++) { clock += 1000; Game.Earn(each * 2 / 3); const card = cards()['ascend_next']; if (i > 200) seen.push([card.label, card.until, Math.floor(Game.HowMuchPrestige(Game.cookiesEarned))]); }
        return seen; })()""")
    assert first[0] == "Prestige 100,200", first
    for label, until, level in seen:
        assert (level < 100_200) is (label == "Prestige 100,200"), (label, level)
        assert until == pytest.approx((int(label.split()[1].replace(",", "")) - level) * 1.5, abs=4)


@pytest.mark.parametrize("baked", [1e40, 1e57, 1e63, 1e80])
def test_prestige_far_beyond_what_numbers_can_count_exactly(game, baked):
    """With this many levels one more or less gets lost in the rounding, and the card still makes sense."""
    game.js(f"Game.cookiesReset = {baked}; Game.prestige = Math.floor(Game.HowMuchPrestige({baked})); have({{ You: 700 }}); Game.cookiesEarned = {baked}; Game.cookies = {baked} / 9; Game.CalculateGains(); 1")
    game.js(f"insight = makeInsight(); for (let i = 0; i < 300; i++) {{ clock += 1000; Game.Earn({baked} / 1e5); cards(); }} 1")
    card = game.js("cards()['ascend_next']")
    assert card["label"].startswith("Prestige ") and 0 < card["until"] <= 3600 and 0 <= card["progress"] <= 1, card


def test_wrinklers_pay_what_the_card_says(game):
    game.js(f"""{{ {LATE} own('Sacrilegious corruption', 'Wrinklerspawn'); Game.wrinklers[2].type = 1; Game.dragonAura2 = 21;
        (M => M.slotGod(M.gods.scorn, 0))(Game.Objects.Temple.minigame); Game.CalculateGains(); }} 1""")
    card = game.js("cards()['ascend_wrinklers']")
    paid = game.js("(() => { const before = Game.cookies; Game.CollectWrinklers(); Game.UpdateWrinklers(); return Game.cookies - before; })()")
    assert card["value"].endswith(" in 11") and amount(card["value"]) == near(paid)
    assert "ascend_wrinklers" not in game.js("cards()")


def test_the_ascension_screen(game):
    game.js(f"{{ {LATE} Game.EarnHeavenlyChips(Game.cookiesEarned, true); Game.OnAscend = 1; Game.BuildAscendTree(); }} 1")
    found = game.js("cards()")
    assert set(found) == {"ascend_chips", "ascend_reach"} and amount(found["ascend_chips"]["value"]) == near(game.js("Game.heavenlyChips"))
    reach = game.js("Object.values(Game.PrestigeUpgrades).filter(one => one.canBePurchased && !one.bought && one.getPrice() <= Game.heavenlyChips).length")
    assert found["ascend_reach"]["value"].startswith(f"{reach} of ")


# ---- Collections


def launch_code():
    """The lines with which the game picks the season when it starts."""
    source = (find_app() / "src/main.js").read_text(encoding="utf-8")
    return source[source.index("Game.baseSeason='';"):source.index("Game.updateLog=")]


@pytest.mark.parametrize("zone", ["Asia/Jakarta", "Europe/Paris", "America/New_York"])
def test_seasons_end_when_the_game_says(game, zone):
    """Ask the game's own lines on every hour of eight years, and compare each season's end with the card."""
    game.call("Emulation.setTimezoneOverride", timezoneId=zone)
    try:
        wrong = game.js(f"""(() => {{
            const at = new Function('time', `const Real = Date, Game = {{}};
                {{ const Date = class extends Real {{ constructor(...parts) {{ if (parts.length) super(...parts); else super(time); }} }}; {launch_code().replace(chr(92), chr(92) * 2).replace('`', '')} }}
                return Game.baseSeason;`);
            const wrong = [], hour = 3600e3, seen = {{}};
            let time = new Date(2024, 0, 1).getTime(), last = at(time - hour);
            const end = new Date(2032, 0, 3).getTime();
            for (; time < end; time += hour) {{
                const season = at(time);
                if (season && season !== last) {{
                    clock = time + 5 * hour; Game.baseSeason = Game.season = season;
                    const card = cards()['season'], stop = clock + card.until * 1000;
                    seen[season] = (seen[season] || 0) + 1;
                    if (at(stop - 2000) !== season || at(stop + 2000) === season) wrong.push([season, new Date(time).toString(), card.until]);
                }}
                last = season;
            }}
            return [wrong, seen];
        }})()""")
    finally:
        game.call("Emulation.setTimezoneOverride", timezoneId="")
    assert wrong[0] == [] and set(wrong[1]) == {"valentines", "fools", "easter", "halloween", "christmas"} and min(wrong[1].values()) >= 8


def test_a_season_past_its_date_or_switched_on(game):
    found = cards(game, "christmas();")["season"]
    assert found["label"] == "Christmas" and found["value"] == "until 31 December" and found["until"] == 11.5 * 86400
    assert cards(game, "clock += 20 * 86400e3;")["season"]["value"] == "until you restart"
    late = cards(game, "Game.baseSeason = ''; Game.season = 'easter'; Game.seasonT = 30 * 600; Game.Unlock('Duck egg');")["season"]
    assert late["value"] == "switched on by you" and late["until"] == 600 and late["tone"] == "warn"


def test_santa_costs_what_it_says(game):
    game.js("christmas(); own('A festive hat'); Game.santaLevel = 4; bank(3000); 1")
    card = game.js("cards()['santa']")
    assert card["value"] == "form 5 of 15" and "3,125" in card["help"]
    game.js("bank(4000); 1")
    assert game.js("cards()['santa'].value") == "form 5 of 15, can evolve"
    assert game.js("Game.UpgradeSanta(); [Game.santaLevel, Game.cookies]") == [5, 875]
    gifts = game.js("cards()['santa_gifts']")
    assert gifts["value"] == "2 of 14" and gifts["help"].startswith("2 still for sale")


def test_finished_collections_disappear(game):
    game.js("christmas(); Game.reindeerClicked = 3; own(...Game.reindeerDrops.slice(1)); 1")
    assert game.js("cards()['reindeer_cookies'].value") == "6 of 7"
    game.js("own(Game.reindeerDrops[0]); 1")
    assert "reindeer_cookies" not in game.js("cards()")


def test_the_golden_switch_bonus(game):
    game.js("have({ Farm: 50 }); own('Golden switch', 'Residual luck', 'Lucky day', 'Get lucky', 'Heavenly luck'); Game.CalculateGains(); 1")
    card, before = game.js("cards()['golden_upgrades']"), game.js("Game.cookiesPs")
    game.js("own('Golden switch [off]'); Game.CalculateGains(); 1")
    assert card["value"] == "+80%, 3 of 10" and game.js("Game.cookiesPs") / before == pytest.approx(1.8)


# ---- Sugar lump


@pytest.mark.parametrize("hours, value, until, seen", [
    (1, "not mature", 19, False), (10, "not mature", 10, False), (11, "not mature", 9, True), (21, "mature, not ripe", 2, True), (23.5, "ripe", 0.5, True)])
def test_lumps(game, hours, value, until, seen):
    """The states and times are those of the game's own tooltip, and the type stays secret as long as it does there."""
    found = cards(game, f"have({{ Farm: 5 }}); bank(2e9); frames(1); Game.computeLumpTimes(); Game.lumpCurrentType = 2; Game.lumpT = clock - {hours} * 3600e3;")
    assert found["lump"]["value"] == value and found["lump"]["until"] == pytest.approx(until * 3600, abs=1)
    tooltip = game.js("Game.lumpTooltip()")
    assert ("lump_type" in found) is seen is ("golden" in tooltip.lower())
    assert (value == "ripe") is ("is ripe" in tooltip) and (value == "mature, not ripe") is ("is mature" in tooltip)


def test_a_ripe_lump_moves_up(game):
    game.js("have({ Farm: 5 }); bank(2e9); frames(1); Game.computeLumpTimes(); Game.goldenClicks = 1; Game.lumpT = clock - 23.5 * 3600e3; 1")
    groups = list(dict.fromkeys(c["group"] for c in game.js("insight.read()")))
    assert groups[:2] == ["Golden cookies", "Sugar lump"]
    game.js("Game.lumpT = clock - 3600e3; 1")
    assert list(dict.fromkeys(c["group"] for c in game.js("insight.read()")))[-1] == "Sugar lump"


# ---- Minigames


def test_garden_times_match_the_tooltips(game):
    game.js(f"{{ {GARDEN} }} 1")
    found = game.js("cards()")
    tips = game.js("""(M => [[2, 2], [3, 2], [2, 3]].map(([x, y]) => M.tileTooltip(x, y)()))(Game.Objects.Farm.minigame)""")
    ticks = [int(re.search(r"\((\d+) ticks?\)", tip).group(1)) for tip in tips]
    tick = found["garden_tick"]["until"]
    assert found["garden_tick"]["value"] == "every 5 min" and tick == pytest.approx(300, abs=1)
    assert found["garden_wither"]["value"] == "Baker's wheat" and found["garden_wither"]["until"] == pytest.approx(tick + (ticks[0] - 1) * 300, abs=1)
    assert found["garden_mature"]["value"] == "Thumbcorn" and found["garden_mature"]["until"] == pytest.approx(tick + (ticks[1] - 1) * 300, abs=1)
    assert found["garden_seed"]["value"] == "Cronerice" and found["garden_seeds"]["value"] == "1 of 34"
    game.js("Game.Objects.Farm.minigame.harvest(2, 3); 1")
    after = game.js("cards()")
    assert after["garden_seeds"]["value"] == "2 of 34" and "garden_seed" not in after
    assert cards(game, "Game.Objects.Farm.minigame.freeze = 1;")["garden_tick"]["value"] == "frozen"


@pytest.mark.parametrize("age, risky", [(90, False), (91, True)])
def test_the_warning_before_a_plant_withers(game, age, risky):
    """Give the same plant 600 last ticks. Without a warning none may be fatal, and with one some are."""
    game.js(f"{{ {GARDEN} }} 1")
    tone = game.js(f"(M => {{ M.plot[2][2] = [1, {age}]; return cards()['garden_wither'].tone; }})(Game.Objects.Farm.minigame)")
    died = game.js(f"""(M => {{ let died = 0;
        for (let i = 0; i < 600; i++) {{ for (const row of M.plot) row.fill(0).forEach((_, x) => row[x] = [0, 0]); M.plot[2][2] = [1, {age}]; M.nextStep = 0; M.logic(); died += M.plot[2][2][0] !== 1; }}
        return died; }})(Game.Objects.Farm.minigame)""")
    assert (tone == "warn") is risky and (died > 0) is risky


def test_magic_times(game):
    """Let the grimoire refill in the game and see when it has enough."""
    game.js("have({ 'Wizard tower': 40 }); Game.Objects['Wizard tower'].level = 1; (M => { M.reset(); M.magic = 3; })(Game.Objects['Wizard tower'].minigame); 1")
    found = game.js("cards()")
    cost = int(found["magic_hand"]["value"].split()[-1])
    enough, full = game.js(f"""(M => {{ let frame = 0, enough = 0; while (M.magic < M.magicM) {{ M.logic(); frame++; if (!enough && M.magic >= {cost}) enough = frame; }} return [enough / 30, frame / 30]; }})(Game.Objects['Wizard tower'].minigame)""")
    assert found["magic_hand"]["until"] == pytest.approx(enough, rel=0.01) and found["magic"]["until"] == pytest.approx(full, rel=0.01)
    assert game.js("cards()['magic'].value").endswith(", full") and game.js("cards()['magic_hand'].value") == "ready"
    spent = game.js("(M => { const had = M.magic; M.castSpell(M.spells['hand of fate']); return had - M.magic; })(Game.Objects['Wizard tower'].minigame)")
    assert spent == cost


@pytest.mark.parametrize("swaps, hours", [(2, 1), (1, 4), (0, 16)])
def test_swaps_come_back_on_time(game, swaps, hours):
    game.js(f"have({{ Temple: 5 }}); Game.Objects.Temple.level = 1; (M => {{ M.reset(); M.swaps = {swaps}; M.swapT = clock - 600e3; }})(Game.Objects.Temple.minigame); 1")
    found = game.js("cards()")
    assert found["swaps"]["value"] == f"{swaps} of 3" and found["swaps"]["until"] == hours * 3600 - 600 and found["slots"]["value"] == "3 empty"
    assert game.js(f"clock += {found['swaps']['until'] - 1} * 1000; Game.Objects.Temple.minigame.logic(); Game.Objects.Temple.minigame.swaps") == swaps
    assert game.js("clock += 2000; Game.Objects.Temple.minigame.logic(); Game.Objects.Temple.minigame.swaps") == swaps + 1


@pytest.mark.parametrize("slot", [0, 1, 2])
def test_the_spirit_of_ages(game, slot):
    game.js(f"have({{ Temple: 5 }}); Game.Objects.Temple.level = 1; (M => {{ M.reset(); M.slotGod(M.gods.ages, {slot}); }})(Game.Objects.Temple.minigame); 1")
    for _ in range(3):
        card = game.js("cards()['ages']")
        shown = game.js("Game.Objects.Temple.minigame.gods.ages.activeDescFunc()")
        assert float(card["value"].split("%")[0]) == pytest.approx(float(re.search(r"([+-][\d.]+)%", shown).group(1)), abs=0.51)
        before, after = game.js(f"[-5, 5].map(off => {{ clock += ({card['until']} + off) * 1000; const text = Game.Objects.Temple.minigame.gods.ages.activeDescFunc(); clock -= ({card['until']} + off) * 1000; return text; }})")
        assert ("+" in before) is not ("+" in after), "it turns when the countdown ends"
        game.js("clock += 5000e3; 1")


def test_stocks_are_worth_what_selling_brings(game):
    game.js("""have({ Bank: 20, Farm: 60, Mine: 60, Grandma: 30 }); Game.Objects.Bank.level = 1; bank(1e15); Game.CalculateGains();
        (M => { M.reset(true); M.logic(); M.brokers = 2; M.tick(); M.buyGood(0, 30); M.buyGood(1, 20); M.tick(); M.tick(); })(Game.Objects.Bank.minigame); 1""")
    found = game.js("cards()")
    worth, spent, kinds = game.js("(M => { const held = M.goodsById.filter(one => one.stock > 0); return [held.reduce((all, one) => all + one.stock * one.val, 0), -M.profit, held.length]; })(Game.Objects.Bank.minigame)")
    assert kinds == 2 and amount(found["market_held"]["value"]) == near(worth)
    percent = int(re.search(r"\(([+-]\d+)%\)", found["market_held"]["value"]).group(1))
    assert percent == pytest.approx((worth / spent - 1) * 100, abs=0.51), "bought once, so the last price is the price"
    # Sell it all and compare.
    earned, total = game.js("(M => { const before = Game.cookies; M.sellGood(0, 10000); M.sellGood(1, 10000); return [Game.cookies - before, M.profit]; })(Game.Objects.Bank.minigame)")
    result = found["market_result"]["value"]
    assert amount(found["market_held"]["help"]) == near(earned) and total == pytest.approx(worth - spent)
    assert (-1 if result.startswith("-") else 1) * amount(result) == pytest.approx(total, abs=max(1, abs(total) * 0.006)), "the game rounds down"
    assert "market_held" not in game.js("cards()")


def test_a_cheap_stock_is_pointed_out(game):
    game.js("""have({ Bank: 5, Farm: 9, Mine: 9, Factory: 9 }); Game.Objects.Bank.level = 3;
        (M => { M.reset(true); Game.T = 0; M.logic(); M.goodsById.forEach(good => { good.val = 80; }); M.goodsById[1].val = 11.5; M.goodsById[2].val = 9; M.goodsById[5].val = 1; })(Game.Objects.Bank.minigame); 1""")
    card = game.js("cards()['market_cheap']")
    assert card["value"] == "Butter at $9" and card["help"].endswith("This one's is $32."), "salt is cheaper but not on the market yet"
    game.js("Game.Objects.Bank.minigame.goodsById[2].val = 17; 1")
    assert "market_cheap" not in game.js("cards()")


# ---- Honest and without spoilers


def test_a_new_player_sees_no_spoilers(game):
    found = cards(game)
    assert set(found) <= {"achievements", "upgrades", "season"}
    found = cards(game, "bank(200); have({ Cursor: 3 }); frames(1);")
    text = json.dumps(found)
    for secret in ("olden", "rinkler", "ump", "restige", "scen", "agic", "arden", "tock", "ragon", "andma"):
        assert secret not in text, secret


@pytest.mark.parametrize("situation", SITUATIONS)
def test_unknown_names_are_not_given_away(game, situation):
    """The game hides achievements that aren't won, buildings that aren't seen, and upgrades that aren't unlocked."""
    found = cards(game, SITUATIONS[situation])
    hidden = game.js("""[...Object.values(Game.Achievements).filter(one => !one.won).map(one => one.dname),
        ...Object.values(Game.Upgrades).filter(one => !one.unlocked && !one.bought).map(one => one.dname)].filter(name => name.length > 9 && name !== 'Golden cookie')""")
    text = " | ".join(c["label"] + " | " + c["value"] + " | " + c["help"] for c in found.values())
    assert [name for name in hidden if name in text] == []


def test_the_code_never_looks_at_what_players_cannot_know():
    """No market moods, no dice, no seeds of random results, and no tooltips, which can reseed the dice."""
    for secret in (r"\.mode\b", r"\.dur\b", r"\.d\b", r"Math\.random", r"seedrandom", r"[tT]ooltip\(", r"descFunc", r"\.desc\b", r"\.last\b(?! \?)", r"fortuneGC", r"forceObj"):
        code = re.sub(r"//.*|/\*.*?\*/", "", SOURCE)
        uses = [m for m in re.findall(rf".*{secret}.*", code) if "dying[0].last" not in m and "one.last" not in m]
        assert not uses, uses
    assert re.findall(r"Game\.seed\b.*", SOURCE) == ["Game.seed + Game.startDate;"], "only to notice another run"


# ---- Other versions, other languages, and speed


def test_survives_a_game_that_lacks_something(game):
    """Take away each thing it uses, one at a time, as another version might."""
    game.js(f"{{ {LATE} }} 1")
    full, used = len(game.js("cards()")), sorted(set(re.findall(r"Game\.([A-Za-z]+)", SOURCE)))
    result = game.js(f"""{json.dumps(used)}.map(name => {{
        const had = Object.getOwnPropertyDescriptor(Game, name), counts = [];
        for (const instead of ['gone', undefined, null, 0, {{}}, () => {{ throw new Error('changed'); }}]) {{
            if (instead === 'gone') delete Game[name]; else Game[name] = instead;
            try {{ const cards = insight.read(); counts.push(Array.isArray(cards) ? cards.length : 'no list'); }}
            catch (problem) {{ counts.push(String(problem)); }}
            Object.defineProperty(Game, name, had);
        }}
        return [name, counts];
    }})""")
    assert len(result) > 60
    for name, counts in result:
        assert all(isinstance(count, int) for count in counts), (name, counts)
        if name not in ("ready", "Objects", "timedout", "OnAscend", "AscendTimer"):
            assert counts[0] >= 1 and max(counts) >= full * 0.4, (name, counts)
    assert len(game.js("cards()")) == full


def test_numbers_look_like_the_games(game):
    shown = game.js("(({ num }) => [0, 7, 7.25, 99.96, 1234.5, 999999, 1234567, 1e6, 9.8765e14, 1.23456e45, -5e7].map(num))(makeInsight())")
    assert shown == ["0", "7", "7.3", "100", "1,234", "999,999", "1.23 million", "1 million", "988 trillion", "1.23 quattuordecillion", "-50 million"]
    game.js("Game.prefs.format = 1; 1")
    assert game.js("(({ num }) => [1234567, 1.5e12, 1.23456e45].map(num))(makeInsight())") == ["1,230,000", "1.50e+12", "1.23e+45"]


def test_lengths_of_time(page):
    assert page.js("(({ span }) => [0, 59, 60, 75, 599, 754, 3600, 5400, 86400, 200000].map(span))(makeInsight())") == [
        "0 s", "59 s", "1 min", "1 min 15 s", "9 min 59 s", "13 min", "1 h", "1 h 30 min", "1 d", "2 d 7 h"]


def test_names_lose_their_markup(game):
    game.js("have({ Cursor: 1 }); bank(1e12); Game.Unlock('Sabl&eacute;s'); Game.RebuildUpgrades(); 1")
    assert game.js("cards()['goal_upgrade'].label") == "Sablés"


def test_sleep_mode(game):
    game.js(f"{{ {MID} }} Game.timedout = true; 1")
    assert list(game.js("cards()")) == ["now_asleep"]


def test_a_challenge_run_hides_what_it_switches_off(game):
    game.js(f"{{ {LATE} }} Game.ascensionMode = 1; Game.CalculateGains(); 1")
    assert not {"lump", "lumps", "garden_tick", "magic", "swaps", "market_tick"} & set(game.js("cards()"))


@pytest.mark.parametrize("situation", ["fresh", "late"])
def test_reading_is_quick(game, situation):
    game.js(f"{{ {SITUATIONS[situation]} }} 1")
    mean = game.js("(() => { insight.read(); const start = performance.now(); for (let i = 0; i < 300; i++) insight.read(); return (performance.now() - start) / 300; })()")
    assert mean < 1, f"{mean:.3f} ms"
