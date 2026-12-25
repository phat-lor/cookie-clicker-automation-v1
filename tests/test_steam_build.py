"""The game as Steam starts it: its saves, its cloud, its mod loader and our mod inside it."""

import importlib.util
import json
import random
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
from real_game import BROWSER, KEY, RealGame, free_port, heard, until
from steam_game import Desktop, SteamGame, encode, write_mod

from cookie_clicker_automation_v1 import install
from cookie_clicker_automation_v1.art import find_app
from cookie_clicker_automation_v1.inside import InsideGame
from cookie_clicker_automation_v1.state import decode, parse

NODE = shutil.which("node")
needs_browser = pytest.mark.skipif(not BROWSER, reason="needs Chromium or Chrome")

# Runs the installed start.js with stand-ins for Electron and Steam, in a folder of its own and with its own clock.
REAL_APP = """
const fs = require('fs'), path = require('path'), Module = require('module');
const folder = process.argv[1], { steps, steam, cloudOn, cloudWorks, cloud } = JSON.parse(fs.readFileSync(0, 'utf8'));
let now = 0, timers = [], hear;
const answers = [], outside = [], achievements = [], names = ['zero', ...Array.from({ length: 1999 }, (_, i) => String(i + 1))];
const later = (action, ms = 5) => timers.push({ at: now + ms, action });  // Steam takes a moment
const run = ms => {
	for (now += ms; ;) {
		const next = timers.filter(t => t.at <= now).sort((a, b) => a.at - b.at)[0];
		if (!next) return;
		timers.splice(timers.indexOf(next), 1);
		next.action();
	}
};
const greenworks = {
	init: () => steam, getAchievementNames: () => names, on() {}, getSteamId: () => ({ steamId: '1' }),
	getNumberOfPlayers: done => later(() => done(4321)),
	activateAchievement: (name, done, fail) => later(() => {
		if (!names.includes(name)) return fail('unknown');
		if (!achievements.includes(name)) achievements.push(name);
		done();
	}),
	clearAchievement: name => { if (achievements.includes(name)) achievements.splice(achievements.indexOf(name), 1); },
	isCloudEnabledForUser: () => cloudOn,
	getCloudQuota: done => { const used = Object.values(cloud).join('').length; later(() => done('104857600', String(104857600 - used))); },
	saveTextToFile: (name, text, done, fail) => later(() => cloudWorks ? (cloud[name] = text, done()) : fail('no')),
	readTextFromFile: (name, done, fail) => later(() => cloudWorks && name in cloud ? done(cloud[name]) : fail('no')),
	deleteFile: (name, done) => { if (cloudWorks && name in cloud) later(() => { delete cloud[name]; done(); }); },
	ugcSynchronizeItems: (place, done) => later(() => done([])),
	ugcGetUserItems: (a, b, c, done) => later(() => done([])), UGCMatchingType: {}, UserUGCListSortOrder: {}, UserUGCList: {},
	ugcUnsubscribe: (id, done) => { outside.push(['unsubscribe', id]); later(done); },
	ugcShowOverlay: id => outside.push(['open overlay', id]),
	ugcPublish: (zip, name, about, image, done) => later(() => done('1')),
	ugcPublishUpdate: (id, zip, name, about, image, done) => later(() => done()),
	setRichPresence: (key, text) => outside.push(['status', text])
};
class Zip { addLocalFolder(place) { outside.push(['publish mod', place]); } writeZip() {} }
class BrowserWindow {
	constructor() { this.webContents = { send: (channel, message) => answers.push(message) }; }
	loadFile(file, { query } = {}) { if (file.endsWith('index.html')) outside.push(['page', Object.keys(query || {}).join()]); }
	close() { outside.push(['closed', '']); }
	setFullScreen(on) { outside.push(['fullscreen', on]); }
	on() {} setMenu() {} setBackgroundColor() {} unmaximize() {} maximize() {} show() {}
}
const electron = {
	BrowserWindow, app: { whenReady: () => Promise.resolve(), on() {}, quit() {} }, ipcMain: { on: (channel, act) => { hear = act; } },
	dialog: { showOpenDialogSync: ({ defaultPath }) => { outside.push(['ask for folder', defaultPath]); return ['/picked']; } },
	shell: { openExternal: url => outside.push(['open website', url]), openPath: place => outside.push(['open folder', place]) }
};
const load = Module._load, fakes = { electron, 'adm-zip': Zip, [path.join(folder, 'greenworks/greenworks')]: greenworks };
Module._load = (name, ...rest) => name in fakes ? fakes[name] : load(name, ...rest);
process.activateUvLoop = () => {};
global.setTimeout = later;
const print = console.log;
console.log = () => {};
require(path.join(folder, 'start.js'));
setImmediate(() => {
	run(2500);  // the loading picture
	for (const step of steps) typeof step === 'number' ? run(step * 1000) : (hear(null, step), run(10));
	const read = place => fs.existsSync(path.join(folder, place)) ? fs.readdirSync(path.join(folder, place)).map(
		name => [place === 'save' ? name : place + '/' + name, fs.readFileSync(path.join(folder, place, name), 'utf8')]) : [];
	print(JSON.stringify({ answers, outside: outside.slice(1), achievements, cloud, disk: Object.fromEntries([...read('save'), ...read('file_outputs')]) }));
});
"""


def real_app(folder, steps, steam, cloud_on, cloud_works, cloud):
    """What the installed start.js answers to these messages, and what it leaves behind."""
    shutil.copy(find_app() / "start.js", folder)
    asked = {"steps": steps, "steam": steam, "cloudOn": cloud_on, "cloudWorks": cloud_works, "cloud": cloud}
    run = subprocess.run([NODE, "-e", REAL_APP, str(folder)], input=json.dumps(asked), check=True, capture_output=True, text=True, timeout=30)
    return json.loads(run.stdout)


def our_app(folder, steps, steam, cloud_on, cloud_works, cloud):
    """The same from the bench."""
    now = 0.0
    desktop = Desktop(folder / "mods", cloud=cloud, steam=steam)
    desktop.cloud_on, desktop.cloud_works, desktop.chosen_folder, desktop.clock = cloud_on, cloud_works, "/picked", lambda: now
    desktop.open_page = lambda query: desktop.outside.append(("page", "modless" if query else ""))
    desktop.close_window = lambda: desktop.outside.append(("closed", ""))
    for step in steps:
        if isinstance(step, int):
            now += step
        else:
            desktop.hear(step)
            now += 0.01
        desktop.run_due()
    return {"answers": desktop.answers, "outside": [list(item) for item in desktop.outside], "disk": desktop.disk,
            "achievements": desktop.achievements, "cloud": desktop.cloud}


def without_details(result):
    """Other words in an error message, or a missing `data` instead of an empty one, make no difference to the game."""
    for answer in result["answers"]:
        if answer["id"] == "electron error":
            answer["data"] = answer["data"].partition("]")[0]
        elif answer["id"].startswith("couldn't load greenworks"):
            answer["id"] = "couldn't load greenworks"
    return result


def every_message(folder):
    """One of each kind that start.js knows, whole and broken, and one it doesn't know."""
    whole, broken = str(folder / "mods/local/a whole mod"), str(folder / "mods/local/broken mod")
    return [
        {"id": "ping", "mes": 5}, "cloud check", {"id": "save", "data": "first save"}, {"id": "save", "data": "later save"},
        {"id": "save", "data": ""}, "save", "backup", "load", {"id": "load", "backup": True}, "cloud read", "cloud purge",
        {"id": "cloud save", "data": "in the cloud"}, {"id": "cloud save"}, "get playersN", "wipe save", "hard reset",
        {"id": "get achiev", "achiev": 7}, {"id": "get achiev", "achiev": "zero"}, {"id": "get achiev", "achiev": 0},
        {"id": "get achiev", "achiev": "unheard of"}, {"id": "get achievs", "list": ["zero", 1, 2, 2, "unheard of", 9]},
        {"id": "get achievs", "list": [3, 4]}, {"id": "get achievs", "list": []}, "get achievs", "reset achievs", 1, 5,
        {"id": "url", "url": "https://example.com/"}, {"id": "url", "url": "file://example.com/"},
        {"id": "url", "url": "steam://run/1"}, "url", "open workshop", {"id": "open workshop", "loc": "123"},
        {"id": "open folder", "loc": "DIR/mods"}, {"id": "open folder", "loc": "/elsewhere"}, "open folder",
        {"id": "select folder", "loc": "DIR/mods"}, "select folder", {"id": "select mod", "loc": whole},
        {"id": "select mod", "loc": broken}, {"id": "select mod", "loc": "/nowhere"}, "publish mod",
        {"id": "publish mod", "mod": {"path": whole, "name": "x"}}, {"id": "publish mod", "mod": {"path": whole}, "update": "5"},
        "get published mods", "load mods", "sync mods", {"id": "unsubscribe workshop", "loc": "5"}, "unsubscribe workshop",
        {"id": "get server image", "handle": 1}, {"id": "fullscreen", "on": 1}, {"id": "fullscreen", "on": 0},
        {"id": "log to file", "list": [["cookies!", "5 cookies"], ["cps", 7]]}, {"id": "update presence", "arr": ["5 cookies", ""]},
        "update presence", {"id": "toggle presence", "val": 1}, "toggle presence", "nonsense", "reload", {"id": "reload", "modless": "1"},
    ]


@pytest.mark.skipif(not NODE, reason="needs Node to run the app's own script")
@pytest.mark.parametrize("seed", range(16))
def test_the_bench_answers_like_the_real_app(tmp_path, seed):
    """Every message start.js knows, in many orders, with and without Steam and its cloud."""
    dice = random.Random(seed)
    mods = tmp_path / "mods/local"
    write_mod(mods / "a whole mod", "", Name="Whole", ID="whole: mod!", Description="Fine", Dependencies=["b mod"], AllowSteamAchievs=1)
    (mods / "a whole mod/thumbnail.png").write_bytes(b"x" * 1000)
    write_mod(mods / "b mod", "", Disabled=1)
    write_mod(mods / "c mod", "", ID="b mod")  # the same ID again
    write_mod(mods / "no script", "", Workshop="123")
    (mods / "no script/main.js").unlink()
    (mods / "broken mod").mkdir()
    (mods / "broken mod/info.txt").write_text("{")
    (mods / "nameless mod").mkdir()
    (mods / "nameless mod/info.txt").write_text('{"ID": "nameless"}')
    (mods / "empty").mkdir()
    (mods / "a file").write_text("")
    if seed == 5:
        (mods / "unreadable/info.txt").mkdir(parents=True)  # then the app fails, and the game gets no answer at all
    steps = every_message(tmp_path)
    if seed:
        steps = dice.choices(steps, k=120 if seed % 2 else 15)
    steps = [step if isinstance(step, int) or dice.random() < 0.2 else
             {**({"id": step} if isinstance(step, str) else step), "callback": number} for number, step in enumerate(steps, 1)]
    if seed != 1:
        steps.insert(0, {"id": "init bridge", "callback": 1000})
    steps += [30, "init bridge", "quit", "cloud check"]
    world = {"steam": seed != 2, "cloud_on": seed != 3, "cloud_works": seed != 4}
    cloud = {"save.txt": "from another computer"} if seed % 2 else {}
    real = without_details(real_app(tmp_path, steps, **world, cloud=dict(cloud)))
    ours = without_details(our_app(tmp_path, steps, **world, cloud=dict(cloud)))
    assert len(real["answers"]) > 2
    for part, expected in real.items():
        assert ours[part] == expected, part


# The game by itself


def edited(save, name=None, born=None, seen=None, baked=None, version=None):
    """The same save with other facts in it. Times are in hours from the original's."""
    sections = decode(save)
    run, misc = sections[2].split(";"), sections[4].split(";")
    run[3] = name or run[3]
    for place, hours in ((1, born), (2, seen)):
        run[place] = str(int(run[place]) + int((hours or 0) * 3600_000))
    if baked is not None:
        misc[0] = misc[1] = str(baked)
        misc[8] = "0"
    sections[0] = version or sections[0]
    sections[2], sections[4] = ";".join(run), ";".join(misc)
    return encode(sections)


def about(save):
    """What makes a save the player's own: everything that doesn't change by itself from second to second."""
    sections = decode(save)
    run, state = sections[2].split(";"), parse(save)
    return {"born": run[1], "name": run[3], "buildings": state.buildings, "upgrades": state.upgrades_bought,
            "achievements": sections[7], "clicks": state.big_cookie_clicks, "prestige": state.prestige, "lumps": state.lumps}


@pytest.fixture(scope="module")
def bakery():
    """The player's own save: a game that has been going for ten days."""
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    game = SteamGame(mods=[])
    try:
        return game.js("""(() => {
            Game.bakeryNameSet('Mine');
            Game.fullDate = Game.startDate = Date.now() - 864e6;
            Game.Earn(5e6);
            Game.cookiesReset = 2.8e16;
            Game.prestige = Game.heavenlyChips = Math.floor(Game.HowMuchPrestige(Game.cookiesReset));
            Game.lumps = Game.lumpsTotal = 5;
            Game.cookieClicks = 4321;
            Game.Objects.Cursor.getFree(20);
            Game.Objects.Grandma.getFree(5);
            Game.Upgrades['Reinforced index finger'].earn();
            Game.LoadSave(Game.WriteSave(1));
            for (let i = 0; i < 400; i++) Game.Logic();  // everything that comes by itself has come
            return Game.WriteSave(1);
        })()""")
    finally:
        game.close()


@pytest.fixture(scope="module")
def advanced():
    """Months later: every building, minigames in use, a season, a buff, a dragon, wrinklers and set-aside upgrades."""
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    game = SteamGame(mods=[])
    try:
        return game.js("""(async () => {
            Game.bakeryNameSet('Mine');
            Game.fullDate = Date.now() - 2e10; Game.startDate = Date.now() - 1e9;
            Game.resets = 3; Game.cookiesReset = 1e33; Game.heavenlyChips = 5e4;
            Game.prestige = Math.floor(Game.HowMuchPrestige(Game.cookiesReset));
            Game.Earn(1e30); Game.lumps = Game.lumpsTotal = 120;
            for (const me of Object.values(Game.Upgrades)) if (['', 'cookie', 'tech'].includes(me.pool) && me.id % 3) me.earn();
            for (const name of ['Legacy', 'Heavenly cookies', 'Season switcher', 'Inspired checklist', 'Permanent upgrade slot I',
                'Twin Gates of Transcendence', 'Heavenly chip secret', 'How to bake your dragon', 'Golden switch', 'A festive hat',
                'A crumbly egg']) Game.Upgrades[name].earn();
            Game.permanentUpgrades[0] = 1;
            for (const me of Object.values(Game.Objects)) { me.getFree(160); me.level = 6; me.totalCookies = 1e25; }
            Game.Win('Cookie Clicker');  // for owning the last building, or it would come whenever the shop is drawn next
            Game.santaLevel = 9; Game.dragonLevel = 12; Game.dragonAura = 4; Game.elderWrath = 3; Game.wrinklersPopped = 12;
            Game.goldenClicks = 80; Game.goldenClicksLocal = 40; Game.reindeerClicked = 9; Game.cookieClicks = 4321;
            // They come by chance, and what a new one has eaten doubles in seconds. Well-fed ones hardly change.
            for (const id of [0, 3]) Object.assign(Game.wrinklers[id], { phase: 2, close: 1, sucked: 1e34 });
            Game.cookiesSucked = 5e34;
            Game.LoadMinigames();
            const loading = () => Object.values(Game.Objects).some(me => me.minigameUrl && !me.minigameLoaded);
            while (loading()) await new Promise(done => setTimeout(done, 50));
            const [bank, garden, temple, tower] = ['Bank', 'Farm', 'Temple', 'Wizard tower'].map(name => Game.Objects[name].minigame);
            Object.values(garden.plants).slice(0, 12).forEach(plant => garden.unlockSeed(plant));
            garden.plot[2][2] = [1, 60]; garden.plot[3][3] = [4, 20];
            temple.slotGod(temple.gods.decadence, 0); temple.slotGod(temple.gods.ages, 1);
            tower.magic = 20; bank.officeLevel = 2; bank.goodsById[0].stock = 50; bank.goodsById[3].stock = 7;
            Game.season = 'christmas'; Game.seasonT = 2e6; Game.seasonUses = 2;
            Game.gainBuff('frenzy', 600, 7);
            Game.vault = [Game.Upgrades.Serendipity.id];
            Game.volume = 35; Game.prefs.format = 1; Game.bgType = 2; Game.milkType = 3;
            Game.LoadSave(Game.WriteSave(1));
            for (let i = 0; i < 900; i++) Game.Logic();
            return Game.WriteSave(1);
        })()""")
    finally:
        game.close()


@contextmanager
def started(*args, **more):
    game = SteamGame(*args, **more)
    try:
        yield game
    finally:
        game.close()


def press(game, key, ctrl=False):
    """A real key press, as from the keyboard."""
    for kind in ("rawKeyDown", "keyUp"):
        game.call("Input.dispatchKeyEvent", type=kind, modifiers=2 if ctrl else 0, key=key, code=f"Key{key.upper()}",
                  windowsVirtualKeyCode=ord(key.upper()))


def press_option(game, words):
    """Open the game's options and press the button that says this."""
    assert game.js(f"""(() => {{
        if (Game.onMenu !== 'prefs') Game.ShowMenu('prefs');
        const it = [...l('menu').querySelectorAll('a')].find(a => a.textContent.trim() === {json.dumps(words)});
        if (it) it.click();
        return !!it;
    }})()"""), words


def wait_for(game, *names):
    """The messages with one of these names, as soon as there is one and the app has dealt with it."""
    until(lambda: game.sent(*names))
    game.settle()
    return game.sent(*names)


@needs_browser
def test_a_first_start_asks_for_the_language():
    with started(mods=[], storage={}) as game:
        until(lambda: game.js("document.querySelectorAll('.langSelectButton').length") > 5)
        assert not game.js("Game.ready")
        game.js("l('langSelect-EN').click(); 1")
        until(lambda: game.js("Game.ready"))
        assert game.js("localStorage.CookieClickerLang") == "EN"
        assert game.js("[!!App, Game.version, Steam.allowSteamAchievs, Game.cookies]") == [True, 2.053, True, 0]


@needs_browser
def test_saves_to_the_drive_and_the_cloud(bakery):
    with started(mods=[], disk={"save.cki": bakery}) as game:
        assert game.js("Game.bakeryName") == "Mine" and not game.sent("save")
        press(game, "s", ctrl=True)
        wait_for(game, "save")
        assert game.disk["save.cki"] == game.cloud["save.txt"] == game.js("localStorage.CookieClickerGame")
        assert about(game.disk["save.cki"]) == about(bakery)
        assert game.js("Game.isSaving") is False

        game.forget()
        game.js("Game.ShowMenu('prefs'); l('cloudSaveButton').click(); 1")
        press_option(game, "Save")
        wait_for(game, "save")
        assert not game.sent("cloud save") and game.disk["save.cki"] != game.cloud["save.txt"]


@needs_browser
def test_saves_by_itself_once_a_minute(bakery):
    with started(mods=[], disk={"save.cki": bakery}) as game:
        a_second_early = game.js("Game.T = Game.fps * 120 - 30; Game.Earn(1e9); Date.now() / 1000")
        saves = wait_for(game, "save")
        assert len(saves) == 1 and saves[0]["time"] - a_second_early > 0.8
        assert parse(game.disk["save.cki"]).cookies > 1e9


SAVES = {
    # name of the case: hours since it was last seen and cookies baked for each, then which one the game takes
    "only on the drive": ({"Drive": (0, 100)}, "Drive"),
    "only in the cloud": ({"Cloud": (0, 100)}, "Cloud"),
    "only in the browser": ({"Browser": (0, 100)}, "Browser"),
    "the drive goes before the browser": ({"Drive": (0, 100), "Browser": (5, 900)}, "Drive"),
    "the cloud and an old copy in the browser": ({"Cloud": (0, 100), "Browser": (-1, 100)}, "Cloud"),
    "more in the cloud, though older": ({"Drive": (0, 100), "Cloud": (-5, 105)}, "Cloud"),
    "more on the drive, though older": ({"Drive": (-5, 105), "Cloud": (0, 100)}, "Drive"),
    "nearly the same, the cloud is newer": ({"Drive": (0, 100), "Cloud": (1, 97)}, "Cloud"),
    "nearly the same, the drive is newer": ({"Drive": (1, 97), "Cloud": (0, 100)}, "Drive"),
    "the very same moment": ({"Drive": (0, 100), "Cloud": (0, 100)}, "Drive"),
}


@needs_browser
@pytest.mark.parametrize("case", SAVES)
def test_loads_the_save_that_the_source_says(bakery, case):
    """The rules are in Steam.getMostRecentSave."""
    places, winner = SAVES[case]
    saves = {name: edited(bakery, name=name, seen=seen, baked=baked * 1e6) for name, (seen, baked) in places.items()}
    storage = {"CookieClickerLang": "EN"} | ({"CookieClickerGame": saves["Browser"]} if "Browser" in saves else {})
    with started(mods=[], disk={"save.cki": saves["Drive"]} if "Drive" in saves else {},
                 cloud={"save.txt": saves["Cloud"]} if "Cloud" in saves else {}, storage=storage) as game:
        assert game.js("Game.bakeryName") == winner


@needs_browser
def test_of_two_different_games_the_latest_is_loaded(bakery):
    poor, rich = edited(bakery, name="Poor", born=5, seen=1, baked=10), edited(bakery, name="Rich", baked=1e12)
    with started(mods=[], disk={"save.cki": poor}, cloud={"save.txt": rich}) as game:
        assert game.js("Game.bakeryName") == "Poor"
    with started(mods=[], disk={"save.cki": rich}, cloud={"save.txt": poor}) as game:
        assert game.js("Game.bakeryName") == "Poor"
    with started(mods=[], disk={"save.cki": "scrambled"}, cloud={"save.txt": rich}) as game:
        assert game.js("Game.bakeryName") == "Rich"


@needs_browser
def test_keeps_the_save_from_before_an_update(bakery):
    old = edited(bakery, name="Before", version="2.052")
    with started(mods=[], disk={"save.cki": old}) as game:
        assert game.disk["OLDsave.cki"] == old
        game.js("Game.bakeryNameSet('After'); Game.toSave = true; 1")
        wait_for(game, "save")
        assert about(game.disk["save.cki"])["name"] == "After" and game.disk["OLDsave.cki"] == old
        game.js("Game.bakeryNameSet('RESTORE BACKUP'); 1")
        until(lambda: game.js("Game.bakeryName") == "Before")


@needs_browser
def test_saves_and_quits_only_once_the_cloud_is_done(bakery):
    with started(mods=[], disk={"save.cki": bakery}) as game:
        game.js("""for (const kind of ['beforeunload', 'pagehide', 'unload']) addEventListener(kind, () => localStorage.closing = kind);
            Game.Earn(1e9); 1""")
        game.desktop.slow["cloud save"] = 2
        press_option(game, "Save & Quit")
        wait_for(game, "save")
        time.sleep(0.4)
        assert game.js("Game.isSaving") and not game.sent("quit")
        game.wait_for_quit()
        assert game.cloud["save.txt"] == game.disk["save.cki"]
        game.restart()
        assert game.js("Game.cookies") > 1e9
        assert game.js("localStorage.closing || ''") == "", "the real app closes without telling the page"


@needs_browser
def test_closing_the_window_loses_what_was_not_saved(bakery):
    with started(mods=[], disk={"save.cki": bakery}) as game:
        game.js("Game.Earn(1e9); 1")
        game.close_window()
        assert game.disk["save.cki"] == bakery
        game.restart()
        assert game.js("Game.cookies") < 1e9
        game.reload()
        assert game.desktop.times_loaded == 2 and game.js("Game.bakeryName") == "Mine"


@needs_browser
def test_tells_steam_about_achievements(bakery):
    with started(mods=[], disk={"save.cki": bakery}) as game:
        first = game.js("Object.values(Game.Achievements).filter(a => a.won).map(a => a.id ? String(a.id) : 'zero')")
        until(lambda: len(game.achievements) >= 3)  # those in the save, one a second
        assert "zero" in first and set(game.achievements) < set(first)
        assert time.time() - game.sent("get achievs")[0]["time"] > 1.9
        game.js("Game.Win('Tiny cookie'); 1")
        until(lambda: game.js("String(Game.Achievements['Tiny cookie'].id)") in game.achievements)


@needs_browser
def test_plays_without_steam(bakery):
    with started(mods=[], disk={"save.cki": bakery}, cloud={"save.txt": edited(bakery, name="Cloud", seen=9)}, steam=False) as game:
        assert game.js("[Game.bakeryName, Steam.cloud]") == ["Mine", False]
        game.js("Game.Win('Tiny cookie'); Game.toSave = true; 1")
        wait_for(game, "save")
        assert about(game.disk["save.cki"])["name"] == "Mine" and about(game.cloud["save.txt"])["name"] == "Cloud"
        assert not game.achievements and game.js("Game.isSaving") is False


# Our mod inside it

OUR_ID = json.loads(install.read("info.txt"))["ID"]


@contextmanager
def playing(save, **more):
    """The game with our mod in it and the bot's side of the connection. Gives (link, game, news from the mod)."""
    news, port, game = [], free_port(), None
    link = InsideGame(news.append, port, KEY)
    assert link.start()
    try:
        game = SteamGame(port, KEY, disk={"save.cki": save, "OLDsave.cki": edited(save, name="Backup")}, **more)
        assert game.js(f"!!Game.mods[{json.dumps(OUR_ID)}]"), f"the mod didn't start: {game.errors}"
        yield link, game, news
    finally:
        if game:
            game.close()
        link.stop()


def clicks_arrive(link, game):
    """Order clicks and see them happen. The game drops some that come too close together."""
    until(lambda: link.connected)
    before = game.js("Game.cookieClicks")
    until(lambda: link.click() and game.js("Game.cookieClicks") >= before + 4)


@needs_browser
def test_our_mod_loads_plays_and_comes_back_after_a_reload(bakery):
    with playing(bakery) as (link, game, news):
        clicks_arrive(link, game)
        assert game.js(f"[Object.keys(Game.mods), Steam.modList, Steam.mods[{json.dumps(OUR_ID)}].disabled, Game.brokenMods]") == [
            [OUR_ID], [OUR_ID], False, []]
        assert link.state.big_cookie_clicks >= 4321  # the player's save, not the empty game from before it was loaded
        assert not game.errors, game.errors

        game.js("Game.killShimmers(); new Game.shimmer('golden', { noWrath: true }); 1")
        link.pop(["golden cookie"])
        until(lambda: heard(news, "popped"))
        link.buy("building", "Cursor", 1e9)
        until(lambda: heard(news, "bought"))
        assert heard(news, "bought")[0]["ok"] and game.js("Game.Objects.Cursor.amount") == 21

        first = link.connection
        with game.reloading():
            game.js("Game.toSave = Game.toReload = true; 1")
        until(lambda: link.connected and link.connection is not first)
        clicks_arrive(link, game)
        assert game.js("Game.Objects.Cursor.amount") == 21
        first = link.connection
        game.restart()
        until(lambda: link.connected and link.connection is not first)
        clicks_arrive(link, game)
        assert not game.errors, game.errors


@needs_browser
def test_plays_on_behind_other_windows_and_minimized(bakery):
    with playing(bakery) as (link, game, _):
        clicks_arrive(link, game)
        game.focus(False)
        until(lambda: game.js("[document.hasFocus(), WindowFocus]") == [False, False])
        clicks_arrive(link, game)
        game.minimize()
        try:
            clicks_arrive(link, game)
            link.look()
            until(lambda: link.latest["hidden"])
        finally:
            game.minimize(False)
        until(lambda: game.js("[document.hasFocus(), WindowFocus]") == [True, True])
        clicks_arrive(link, game)


@needs_browser
def test_our_mod_leaves_steam_achievements_working(bakery, tmp_path):
    number = "String(Game.Achievements['Tiny cookie'].id)"
    with playing(bakery) as (link, game, _):
        until(lambda: link.connected)
        assert game.js("Steam.allowSteamAchievs") and game.sent("get achievs")
        game.js("Game.Win('Tiny cookie'); 1")
        until(lambda: game.js(number) in game.achievements)
    # A mod without that promise in its info.txt keeps them from Steam, whatever ours says.
    with started(mods=[write_mod(tmp_path / "other", "")], disk={"save.cki": bakery}) as game:
        game.js("Game.Win('Tiny cookie'); 1")
        game.settle()
        assert not game.sent("get achiev", "get achievs") and not game.achievements


@needs_browser
def test_other_mods_do_not_stop_ours(bakery, tmp_path):
    """The three that come with the game, and two that are broken."""
    ours = tmp_path / "ours/mods/local" / install.FOLDER_NAME
    port = free_port()
    write_mod(ours, install.joined_source(port, KEY)).joinpath("info.txt").write_text(install.read("info.txt"), encoding="utf-8")
    folders = [ours, write_mod(tmp_path / "a broken script", "this is not a script"), write_mod(tmp_path / "a broken info", "")]
    (folders[2] / "info.txt").write_text("nothing")
    for name in ("sampleMod", "coolerSampleMod", "languageSampleMod"):
        folder = shutil.copytree(find_app() / "mods/local" / name, tmp_path / name)
        info = json.loads((folder / "info.txt").read_text())
        (folder / "info.txt").write_text(json.dumps({**info, "Disabled": 0}))
        folders.append(folder)
    link = InsideGame(lambda _: None, port, KEY)
    assert link.start()
    try:
        with started(mods=folders, disk={"save.cki": bakery}) as game:
            clicks_arrive(link, game)
            # The cooler sample needs the plain one, which comes later in the alphabet, so the game leaves it out.
            assert set(game.js("Object.keys(Game.mods)")) == {OUR_ID, "sample mod"}
            assert game.js("Game.brokenMods") == ["a broken info"]
            assert any("a broken script" in error or "SyntaxError" in error for error in game.errors)
    finally:
        link.stop()


@needs_browser
def test_a_game_without_mods_keeps_ours_switched_off_until_the_player_changes_that(bakery):
    """After an error the game offers to start without mods. From then on its save says that they are off."""
    with playing(bakery) as (link, game, _):
        until(lambda: link.connected)
        game.reload(modless=True)
        until(lambda: not link.connected)
        assert game.js("[Object.keys(Game.mods), Game.bakeryName]") == [[], "Mine"]
        game.js("Game.toSave = true; 1")
        wait_for(game, "save")
        assert f"META:*{OUR_ID};" in "|".join(decode(game.disk["save.cki"]))
        game.restart()
        assert game.js("Object.keys(Game.mods)") == [] and not link.connected

        game.js("Steam.modsPopup(); l('mod-0').click(); 1")
        game.js("l('modDisable').click(); 1")
        with game.reloading():
            game.js("l('promptOption0').click(); 1")
        clicks_arrive(link, game)


# Blatant mode plays on a copy of the save, and nothing of it may get out

HAS_SUITE = all((install.FILES / name).exists() for name in ("vault.js", "blatant.js"))
needs_vault = pytest.mark.skipif(not (BROWSER and (install.FILES / "vault.js").exists()), reason="needs the vault and a browser")
needs_suite = pytest.mark.skipif(not (BROWSER and HAS_SUITE), reason="needs blatant mode and a browser")
WRITES = ("save", "cloud save", "backup", "cloud purge", "wipe save", "hard reset", "reset achievs", "get achiev", "get achievs")
STATUS = "update presence"  # shows the number of cookies to the player's friends


def wish(link, **values):
    """What the player wants from the suite, as the bot passes it on."""
    link.order(do="suite", values={"blatant": False, "blatant_real": False, "hold_steam": True, "extras": {}} | values)


def suite(news):
    return (heard(news, "suite") or [{}])[-1]


def told(news):
    return [note["text"] for note in heard(news, "note")]


def locked(game):
    """Whether the game's place for its save can't be written to, which is what the sandbox is for."""
    return game.js("""(() => {
        localStorageSet('CookieClickerGame test', '1');
        const written = localStorageGet('CookieClickerGame test');
        localStorage.removeItem('CookieClickerGame test');
        return !written;
    })()""")


def blatant_on(link, **values):
    """It never comes on with the first message after the connection, so there are two."""
    until(lambda: link.connected)
    wish(link)
    wish(link, blatant=True, **values)


SPOIL = """
    Game.bakeryNameSet('Sandbox');
    Game.Earn(1e50);
    Game.Objects.Cursor.getFree(300);
    Game.Upgrades['Lucky day'].earn();
    Game.Win(['Tiny cookie', 'Cheated cookies taste awful']);
    Game.lumps = 999; 1"""


@contextmanager
def sandbox(save, **more):
    """Playing on a copy with a name and a fortune of its own. Gives the real save as it was on the way in, too."""
    with playing(save, **more) as (link, game, news):
        blatant_on(link)
        until(lambda: locked(game))
        game.settle()
        real = game.disk["save.cki"]
        assert about(real) == about(save) and game.cloud["save.txt"] == real
        game.js(SPOIL)
        game.forget()
        yield link, game, news, real


def nothing_got_out(game, real, *also):
    """The app heard nothing, and all three places with a save still hold the real one."""
    game.settle()
    assert not game.sent(*WRITES, *also), {message["id"] for message in game.sent(*WRITES, *also)}
    assert game.disk["save.cki"] == real and game.cloud["save.txt"] == real
    assert game.js("localStorage.CookieClickerGame") == real


def next_save(game, start):
    """Do something that makes the game save, and wait until it has written that save somewhere."""
    game.js("Game.lastSaveData = ''; 1")
    for patience in (4, 8, 16):  # a busy computer can skip the very moment
        start()
        try:
            return until(lambda: game.js("Game.lastSaveData") != "", patience)
        except AssertionError:
            continue
    raise AssertionError("it never saved")


def by_itself(game):
    next_save(game, lambda: game.js("Game.T = Game.fps * 120 - 5; 1"))


def by_import(game):
    code = edited(game.disk["save.cki"], name="Imported")
    game.js(f"window.stays = 1; Game.ImportSave({json.dumps(code)}); l('promptOption0').click(); 1")
    until(lambda: game.js("Game.bakeryName") == "Imported")
    by_itself(game)
    assert game.js("window.stays")


def by_wiping(game):
    press_option(game, "Wipe save")
    game.js("l('promptOption0').click(); 1")
    game.js("l('promptOption0').click(); 1")
    until(lambda: game.js("Game.cookiesEarned") < 1e6)
    by_itself(game)


def by_ascending(game):
    game.js("Game.Ascend(1); Game.AscendTimer = Game.AscendDuration; 1")
    until(lambda: game.js("Game.OnAscend"))
    game.js("Game.PurchaseHeavenlyUpgrade(Game.Upgrades.Legacy.id); Game.Reincarnate(1); 1")
    until(lambda: not game.js("Game.OnAscend"))
    by_itself(game)


def by_leaving_midway(game):
    """Still among the heavenly upgrades when blatant mode goes off."""
    game.js("Game.Ascend(1); Game.AscendTimer = Game.AscendDuration; 1")
    until(lambda: game.js("Game.OnAscend"))


def by_leaving_a_question(game):
    """One click away from wiping everything when blatant mode goes off."""
    game.js("Game.HardReset(1); 1")
    assert game.js("Game.promptOn")


def by_sleeping(game):
    """Sleep mode saves, and waking up loads the save again."""
    game.js("Game.Timeout(); 1")
    game.js("Game.Resume(); 1")
    time.sleep(0.3)
    assert game.js("Game.bakeryName") == "Sandbox"
    by_itself(game)


def by_backup(game):
    game.js("Game.bakeryNameSet('RESTORE BACKUP'); 1")
    until(lambda: game.js("Game.bakeryName") == "Backup")
    by_itself(game)


def by_purging(game):
    game.js("Steam.cloud = true; 1")
    press_option(game, "Purge Cloud")


def by_other_mods(game):
    """The ways that another mod could take."""
    game.js("const other = Game.WriteSave(1); Steam.save(other); Steam.hardSave(other); App.gotAchiev(3); Steam.resetAchievs();"
            "Steam.justLoadedSave(); localStorageSet(Game.SaveTo, other); localStorage.setItem(Game.SaveTo + 'Old', other); 1")


INSIDE = {
    "the minute's save": by_itself,
    "Ctrl+S": lambda game: next_save(game, lambda: press(game, "s", ctrl=True)),
    "the Save button": lambda game: next_save(game, lambda: press_option(game, "Save")),
    "an import": by_import, "a wipe": by_wiping, "an ascension": by_ascending, "half an ascension": by_leaving_midway,
    "an open question": by_leaving_a_question, "sleep mode": by_sleeping,
    "the game's own backup": by_backup, "an emptied cloud": by_purging, "another mod": by_other_mods,
}


@needs_vault
@pytest.mark.parametrize("way", INSIDE)
def test_nothing_from_the_sandbox_gets_out(bakery, way):
    with sandbox(bakery) as (link, game, news, real):
        INSIDE[way](game)
        nothing_got_out(game, real, STATUS)
        assert locked(game) and not game.js("Steam.allowSteamAchievs")

        wish(link)
        until(lambda: not locked(game))
        assert about(game.js("Game.WriteSave(1)")) == about(real), told(news)
        nothing_got_out(game, real)
        assert game.js("[Game.promptOn, Game.OnAscend, Game.AscendTimer, Game.isSaving]") == [0, 0, 0, False]
        next_save(game, lambda: press(game, "s", ctrl=True))
        wait_for(game, "save")
        assert about(game.disk["save.cki"]) == about(real) and game.cloud["save.txt"] == game.disk["save.cki"]
        game.js("Game.Win('Tiny cookie'); 1")
        until(lambda: game.js("String(Game.Achievements['Tiny cookie'].id)") in game.achievements)
        assert not game.errors, game.errors


def by_quitting(game):
    press_option(game, "Save & Quit")
    game.wait_for_quit()
    game.restart()


def by_changing_language(game):
    with game.reloading():
        game.js("Game.showLangSelection(); l('langSelect-EN').click(); 1")


def by_changing_mods(game):
    game.js("Steam.modsPopup(); l('mod-0').click(); 1")
    game.js("l('modDisable').click(); 1")
    game.js("l('modDisable').click(); 1")
    with game.reloading():
        game.js("l('promptOption0').click(); 1")


def by_crashing(game):
    """The computer goes off a second after the sandbox began, before the browser has written its storage down."""
    storage = game.js("({ ...localStorage })")
    game.restart({key: value for key, value in storage.items() if key in ("CookieClickerLang", "CookieClickerGame")})


ENDINGS = {
    "a reload": lambda game: game.reload(), "saving and quitting": by_quitting, "closing the window": lambda game: game.restart(),
    "a crash": by_crashing, "another language": by_changing_language, "other mods": by_changing_mods,
}


@needs_vault
@pytest.mark.parametrize("way", ENDINGS)
def test_the_real_game_is_back_after_the_sandbox_is_cut_off(bakery, way):
    with sandbox(bakery) as (link, game, _, real):
        first = link.connection
        ENDINGS[way](game)
        assert about(game.js("Game.WriteSave(1)")) == about(real)
        assert not [message for message in game.sent("save", "cloud save", "cloud purge", "reset achievs", "get achiev")]
        assert game.disk["save.cki"] == real and game.cloud["save.txt"] == real
        until(lambda: link.connected and link.connection is not first)
        wish(link, blatant=True)  # the bot may not have heard yet, but the switch always starts off
        time.sleep(0.3)
        assert not locked(game) and game.js("Steam.allowSteamAchievs")
        next_save(game, lambda: press(game, "s", ctrl=True))
        wait_for(game, "save")
        assert about(game.disk["save.cki"]) == about(real)


def everything(game):
    """The whole game in numbers and names, in the save and outside of it."""
    sections = decode(game.js("Game.WriteSave(1)"))
    fields = {f"{place}.{number}": field for place, section in enumerate(sections) if place not in (6, 7)
              for number, field in enumerate(re.split("[;, !:]", section))}
    del fields["2.2"]  # the time of the save
    fields |= {"upgrades": sections[6], "achievements": sections[7]}
    return fields | game.js("""(() => {
        const names = list => list.map(me => me.name).join(), minigames = Object.values(Game.Objects).filter(me => me.minigameLoaded);
        return {
            cps: Game.cookiesPs, click: Game.mouseCps(), milk: Game.milkProgress, owned: [Game.BuildingsOwned, Game.UpgradesOwned].join(),
            store: names(Game.UpgradesInStore), buffs: Object.keys(Game.buffs).join(), effects: JSON.stringify(Game.effs),
            minigames: names(minigames), gods: Object.values(Game.Objects.Temple.minigame.slot).join(), season: Game.season,
            waiting: [Game.shimmers.length, Game.promptOn, Game.OnAscend, Game.toSave, Game.toReload, Game.toQuit].join()
        };
    })()""")


def nearly(one, other):
    """The same, or numbers that a few seconds of play explain. Nothing in the sandbox is that close to the real game."""
    if one == other:
        return True
    try:
        return abs(float(one) - float(other)) <= max(400, abs(float(one)) * 0.1)
    except ValueError:
        return False


def differences(one, other):
    return {name: (one.get(name), value) for name, value in other.items() if not nearly(str(one.get(name)), str(value))}


@needs_vault
def test_an_advanced_game_comes_back_as_after_a_restart(advanced):
    with playing(advanced) as (link, game, _):
        blatant_on(link)
        until(lambda: locked(game))
        game.js(SPOIL + """;
            const [bank, garden, temple] = ['Bank', 'Farm', 'Temple'].map(name => Game.Objects[name].minigame);
            garden.harvestAll(); garden.plot[1][1] = [9, 50]; temple.slotGod(temple.gods.ruin, 0); bank.goodsById[0].stock = 0;
            for (const me of Object.values(Game.Objects)) { me.level = 10; me.amount = 3; }
            Game.season = 'halloween'; Game.dragonAura = 2; Game.dragonLevel = 20; Game.santaLevel = 14; Game.elderWrath = 1;
            Game.gainBuff('click frenzy', 600, 777); new Game.shimmer('golden'); Game.vault = []; Game.permanentUpgrades[1] = 5;
            Game.volume = 99; Game.recalculateGains = 1; 1""")
        by_ascending(game)
        time.sleep(1)
        during = everything(game)
        wish(link)
        until(lambda: not locked(game))
        time.sleep(1)
        after = everything(game)
        game.restart()
        time.sleep(1)
        expected = everything(game)
        assert len(differences(during, expected)) > 50
        assert not differences(after, expected)


@needs_vault
def test_waking_up_after_the_sandbox_brings_the_real_game(bakery):
    with sandbox(bakery) as (link, game, _, real):
        game.js("Game.Timeout(); 1")
        wish(link)
        until(lambda: link.look() and not link.latest["blatant"])
        game.js("Game.Resume(); 1")
        game.settle()
        until(lambda: game.js("Game.bakeryName") == "Mine")
        next_save(game, lambda: press(game, "s", ctrl=True))
        wait_for(game, "save")
        assert about(game.disk["save.cki"]) == about(real)


@needs_vault
def test_the_real_game_is_back_when_the_bot_goes_away(bakery):
    with sandbox(bakery) as (link, game, _, real):
        link.stop()
        until(lambda: not locked(game), 12)
        assert about(game.js("Game.WriteSave(1)")) == about(real)
        nothing_got_out(game, real)


def everything_on(items):
    """Every switch on, every slider at its end and every list at its last choice."""
    top = {"toggle": lambda item: True, "range": lambda item: item["max"], "choice": lambda item: item["options"][-1]["value"]}
    return {item["id"]: top[item["type"]](item) for item in items if item["type"] in top}


@needs_suite
def test_every_cheat_stays_in_the_sandbox(advanced):
    """All of them at once, and then every button there is."""
    with sandbox(advanced) as (link, game, news, real):
        until(lambda: heard(news, "catalogue"))
        items = [item for item in heard(news, "catalogue")[-1]["items"] if item["tier"] == "blatant"]
        assert len(items) > 30
        wish(link, blatant=True, extras=everything_on(items))
        for item in items:
            if item["type"] == "action":
                link.order(do="act", id=item["id"], value=1)
                time.sleep(0.05)
        time.sleep(1)
        press(game, "s", ctrl=True)
        time.sleep(1)
        assert suite(news)["sandbox"] and suite(news)["steam_held"]
        nothing_got_out(game, real, STATUS)

        wish(link)
        until(lambda: not locked(game))
        nothing_got_out(game, real)
        time.sleep(1)
        after = everything(game)
        game.restart()
        time.sleep(1)
        assert not differences(after, everything(game))
        problems = [text for text in told(news) if "problem" in text]
        assert not game.errors and not problems, (game.errors, problems)


@needs_suite
def test_a_cheated_save_keeps_its_achievements_from_steam(bakery):
    """Playing for real goes into the real save, but Steam can't take achievements back."""
    tiny = "String(Game.Achievements['Tiny cookie'].id)"
    with playing(bakery) as (link, game, news):
        until(lambda: link.connected)
        game.settle()
        game.forget()
        blatant_on(link, blatant_real=True)
        until(lambda: suite(news).get("blatant"))
        assert not suite(news)["sandbox"] and suite(news)["steam_held"] and not locked(game)
        point = suite(news)["vault"][0]
        link.order(do="act", id="blatant_money_year")
        until(lambda: game.js("Game.cookies") > 1e7)
        game.js("Game.Win('Tiny cookie'); 1")
        press(game, "s", ctrl=True)
        wait_for(game, "save")
        assert parse(game.disk["save.cki"]).cookies > 1e7

        first = link.connection
        wish(link)
        until(lambda: not suite(news)["blatant"])
        game.forget()
        game.restart()
        until(lambda: link.connected and link.connection is not first)
        wish(link)
        until(lambda: suite(news).get("steam_held") and link.click())
        assert game.js("Game.HasAchiev('Tiny cookie') && !Steam.allowSteamAchievs")
        assert not game.sent("get achiev", "get achievs") and game.js(tiny) not in game.achievements

        link.order(do="vault", what="restore", id=point["id"])
        until(lambda: not suite(news)["steam_held"])
        game.settle()
        assert not game.js("Game.HasAchiev('Tiny cookie')") and game.js("Game.cookies") < 1e7
        assert about(game.disk["save.cki"])["achievements"] == about(bakery)["achievements"]
        assert game.cloud["save.txt"] == game.disk["save.cki"]
        game.js("Game.Win('Tiny cookie'); 1")
        until(lambda: game.js(tiny) in game.achievements)


def cheat_for_real(link, game, news):
    """Play on the real save, bake far too much and win an achievement. Returns the restore point from before."""
    blatant_on(link, blatant_real=True)
    until(lambda: suite(news).get("blatant"))
    for _ in range(5):
        link.order(do="act", id="blatant_money_thousand")
    until(lambda: game.js("Game.cookies") > 1e20)
    game.js("Game.Win('Tiny cookie'); 1")
    press(game, "s", ctrl=True)
    wait_for(game, "save")
    wish(link)
    until(lambda: not suite(news)["blatant"])
    game.forget()
    return suite(news)["vault"][0]["id"]


def steam_was_asked(game):
    """Whether the game told Steam about the achievement that was cheated."""
    time.sleep(0.3)
    game.settle()
    number = game.js("Game.Achievements['Tiny cookie'].id")
    return any(number in message.get("list", [message.get("achiev")]) for message in game.sent("get achiev", "get achievs"))


@needs_suite
@pytest.mark.parametrize("way", ["another computer", "a crash"])
def test_the_hold_on_achievements_goes_where_the_save_goes(bakery, way):
    """Steam brings the cloud save to another computer, or back after installing the game again. After a crash the
    save file has everything, but not the browser's storage, which is written down seconds later."""
    with playing(bakery) as (link, game, news):
        until(lambda: link.connected)
        before = game.js("({ ...localStorage })")
        cheat_for_real(link, game, news)
        if way == "another computer":
            game.disk.clear()
            before = {"CookieClickerLang": "EN"}
        game.restart(storage=before)
        assert game.js("Game.HasAchiev('Tiny cookie')") and not steam_was_asked(game)


@needs_suite
def test_going_back_also_counts_when_the_cloud_was_out_of_reach(bakery):
    """The cheated save is still in the cloud then, and the game would rather have that one, because it has more cookies."""
    with playing(bakery) as (link, game, news):
        until(lambda: link.connected)
        point = cheat_for_real(link, game, news)
        game.desktop.cloud_on = False
        link.order(do="vault", what="restore", id=point)
        until(lambda: game.js("Game.cookies") < 1e8)
        game.settle()
        game.desktop.cloud_on = True
        game.restart()
        until(lambda: game.js("Game.cookies") < 1e8)  # the game loads the one from the cloud, and the vault notices
        assert not steam_was_asked(game) and not game.js("Game.HasAchiev('Tiny cookie')")
        assert parse(game.disk["save.cki"]).cookies < 1e8 and game.cloud["save.txt"] == game.disk["save.cki"]


# The same script in the web version, and the stand-alone script as a Steam mod


@needs_browser
def test_the_same_script_works_in_the_web_version():
    news, port = [], free_port()
    link = InsideGame(news.append, port, KEY)
    assert link.start()
    game = None
    try:
        game = RealGame(port, KEY)
        assert game.js("typeof App === 'undefined' || !App") and game.mod.read_text(encoding="utf-8") == install.joined_source(port, KEY)
        game.load_mod()
        clicks_arrive(link, game)
        if (install.FILES / "vault.js").exists():
            game.js("Game.fullDate -= 1e9; Game.bakeryNameSet('Mine'); Game.Earn(5e6); 1")
            blatant_on(link)
            until(lambda: locked(game))
            real = game.js("localStorage.CookieClickerGame")
            game.js(SPOIL)
            by_itself(game)
            assert game.js("localStorage.CookieClickerGame") == real and about(real)["name"] == "Mine"
            wish(link)
            until(lambda: not locked(game))
            assert game.js("Game.bakeryName") == "Mine"
            next_save(game, lambda: press(game, "s", ctrl=True))
            assert about(game.js("localStorage.CookieClickerGame"))["name"] == "Mine"
    finally:
        if game:
            game.close()
        link.stop()


def stand_alone():
    """The stand-alone Steam mod, fresh from its sources."""
    path = Path(__file__).parents[1] / "browser/build.py"
    if not path.exists():
        pytest.skip("the stand-alone script isn't there")
    spec = importlib.util.spec_from_file_location("browser_build", path)
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    return build.outputs()


def alone(game, code):
    return game.js(f"CookieClickerAutomation.{code}")


@pytest.fixture
def without_bot(tmp_path):
    files, folder = stand_alone(), tmp_path / "standAlone"
    write_mod(folder, files["steam-mod/main.js"])
    (folder / "info.txt").write_text(files["steam-mod/info.txt"], encoding="utf-8")
    return folder


@needs_browser
def test_the_stand_alone_mod_plays_and_comes_back(bakery, without_bot):
    with started(mods=[without_bot], disk={"save.cki": bakery}) as game:
        until(lambda: (alone(game, "status().counts['big cookie']") or 0) > 5)
        assert game.js("[Steam.allowSteamAchievs, Game.brokenMods.length]") == [True, 0]
        assert game.js("Game.cookieClicks") > 4321
        game.reload()
        until(lambda: (alone(game, "status().counts['big cookie']") or 0) > 5)
        alone(game, "stop()")
        assert game.js("typeof CookieClickerAutomation") == "undefined"
        assert not game.errors, game.errors


@needs_browser
def test_the_stand_alone_mod_steps_aside_for_the_other_one(bakery, without_bot):
    link = InsideGame(lambda _: None, free_port(), KEY)
    assert link.start()
    try:
        ours = write_mod(without_bot.parent / install.FOLDER_NAME, install.joined_source(link.port, KEY))
        (ours / "info.txt").write_text(install.read("info.txt"), encoding="utf-8")
        with started(mods=[ours, without_bot], disk={"save.cki": bakery}) as game:
            clicks_arrive(link, game)
            assert game.js("[Object.keys(Game.mods).length, typeof CookieClickerAutomation]") == [2, "undefined"]
            assert any("stepped aside" in line for line in game.console) and not game.errors
    finally:
        link.stop()


@needs_suite
def test_the_stand_alone_mod_keeps_its_sandbox_to_itself(bakery, without_bot):
    with started(mods=[without_bot], disk={"save.cki": bakery, "OLDsave.cki": edited(bakery, name="Backup")}) as game:
        until(lambda: alone(game, "status().state") == "running")
        assert alone(game, "blatant(true)"), alone(game, "status().events")
        game.settle()
        real = game.disk["save.cki"]
        game.js(SPOIL)
        game.forget()
        for name, way in INSIDE.items():
            if name not in ("half an ascension", "an open question", "sleep mode"):
                way(game)
                nothing_got_out(game, real, STATUS)
        assert alone(game, "status().suite.sandbox") and alone(game, "status().suite.steam_held")
        alone(game, "blatant(false)")
        assert about(game.js("Game.WriteSave(1)"))["name"] == "Mine" and not alone(game, "status().suite.sandbox")

        assert alone(game, "blatant(true)")
        game.settle()
        real = game.disk["save.cki"]
        game.js(SPOIL)
        game.forget()
        game.restart()
        assert game.js("Game.bakeryName") == "Mine" and game.disk["save.cki"] == game.cloud["save.txt"] == real
        until(lambda: alone(game, "status().state") == "running")
        assert not alone(game, "status().suite.blatant") and game.js("Steam.allowSteamAchievs")
        assert not game.errors, game.errors


# The game's own browser is Chromium 87, from November 2020

NEWER = r"""
const fs = require('fs');
const { parse } = require('internal/deps/acorn/acorn/dist/acorn'), { full } = require('internal/deps/acorn/acorn-walk/dist/walk');
// What came after Chromium 87, by the version it came with.
const table = lines => new Map(lines.trim().split('\n').flatMap(line => {
	const [version, ...names] = line.trim().split(/\s+/);
	return names.map(name => [name, version]);
}));
const CALLS = table(`
	92 at randomUUID
	93 hasOwn
	97 findLast findLastIndex
	99 roundRect createConicGradient showPicker supportedValuesOf
	100 throwIfAborted
	105 checkVisibility
	110 toSorted toReversed toSpliced with
	111 isWellFormed toWellFormed startViewTransition
	114 showPopover hidePopover togglePopover
	117 groupBy
	119 withResolvers
	120 canParse
	121 fromAsync
	122 union intersection difference symmetricDifference isSubsetOf isSupersetOf isDisjointFrom toArray
	124 setHTMLUnsafe parseHTMLUnsafe
	125 getHTML
	133 moveBefore
	134 requestClose`);
const NAMES = table(`
	94 scheduler
	95 reportError URLPattern
	98 structuredClone
	102 navigation
	103 AbortSignal.timeout
	105 Highlight Response.json
	114 ToggleEvent
	116 AbortSignal.any documentPictureInPicture
	122 Iterator
	128 Promise.try
	134 DisposableStack
	136 RegExp.escape`);
const PROPERTIES = table(`
	102 inert
	114 popover popoverTargetElement`);
const STYLES = table(`
	88 aspect-ratio
	89 border-start-start-radius border-start-end-radius border-end-start-radius border-end-end-radius forced-color-adjust
	93 accent-color
	94 scrollbar-gutter
	95 contain-intrinsic-size contain-intrinsic-width contain-intrinsic-height
	101 font-palette
	104 scale rotate translate object-view-box
	105 container container-type container-name
	110 initial-letter
	111 baseline-source view-transition-name
	112 animation-composition
	114 text-wrap white-space-collapse
	115 animation-timeline animation-range scroll-timeline view-timeline
	117 overlay transition-behavior
	120 mask mask-image mask-size mask-position mask-repeat mask-composite mask-clip mask-origin mask-mode
	121 scrollbar-width scrollbar-color
	123 field-sizing
	125 anchor-name position-anchor position-area position-try
	129 interpolate-size
	130 text-wrap-mode text-wrap-style
	133 text-box text-box-trim text-box-edge
	136 print-color-adjust
	139 corner-shape`);
const SELECTORS = table(`
	88 :is :where
	89 ::file-selector-button ::target-text
	105 :has :modal ::highlight
	110 :autofill
	114 :popover-open
	119 :user-valid :user-invalid
	120 :dir
	125 :state
	131 ::details-content
	133 :open
	91 @counter-style
	99 @layer
	105 @container
	117 @starting-style
	118 @scope
	125 @position-try
	126 @view-transition`);
const FUNCTIONS = table(`
	101 hwb
	105 @container
	111 color-mix oklch oklab lab lch sin cos tan
	113 linear image-set
	119 xywh
	120 sqrt pow exp
	123 light-dark
	125 round anchor
	129 calc-size`);
const UNITS = /(?<![\w#.-])[\d.]+(?:[dsl]v[hwib]|[dsl]vmin|[dsl]vmax|cq[whib]|cqmin|cqmax|r?lh|r?cap|r?ic)\b/g;
const camel = name => name.replace(/-(.)/g, (_, letter) => letter.toUpperCase());
const KEYS = new Map([...STYLES].map(([name, version]) => [camel(name), version]));

for (const file of process.argv.slice(1)) {
	const code = fs.readFileSync(file, 'utf8');
	const say = (node, what, version) => console.log(`${file}:${code.slice(0, node.start || node).split('\n').length}: ${what} (Chromium ${version})`);
	const styles = (text, start) => {
		const each = (pattern, act) => { for (const found of text.matchAll(pattern)) act(found, start + found.index); };
		if (!/[{;][^{}]*:/.test(text)) return;
		each(/(?<![\w-])([a-z][a-z-]*)\s*:[^:;{}]*(?=[;}]|$)/g, ([, name], at) => {
			// An older spelling right beside it does the job there.
			const older = name === 'scrollbar-width' ? '::-webkit-scrollbar' : `-webkit-${name}:`;
			if (STYLES.has(name) && !text.includes(older)) say(at, name, STYLES.get(name));
		});
		each(/(?:::?|@)[a-z][a-z-]*/g, ([name], at) => { if (SELECTORS.has(name)) say(at, name, SELECTORS.get(name)); });
		each(/(?<![\w.-])([a-z][a-z-]*)\(/g, ([, name], at) => { if (FUNCTIONS.has(name)) say(at, name + '()', FUNCTIONS.get(name)); });
		each(UNITS, ([size], at) => say(at, size, 105));
		each(/overflow(?:-[xy])?:\s*clip/g, ([name], at) => say(at, name, 90));
		each(/\((?:min-|max-)?(?:width|height)\s*[<>]/g, ([name], at) => say(at, name, 104));
	};
	let tree;
	try { tree = parse(code, { ecmaVersion: 'latest' }); } catch (problem) { console.log(`${file}: ${problem.message}`); continue; }
	full(tree, node => {
		const { type } = node, called = type === 'CallExpression' && (node.callee.property || node.callee).name;
		if (type === 'StaticBlock') say(node, 'a static block', 94);
		if (type === 'BinaryExpression' && node.left.type === 'PrivateIdentifier') say(node, '# in', 91);
		if (type === 'Literal' && node.regex && /[dv]/.test(node.regex.flags)) say(node, '/' + node.regex.flags, 90);
		if (called && node.callee.property && CALLS.has(called)) say(node.callee.property, called + '()', CALLS.get(called));
		if (called === 'addEventListener' && node.arguments[2] && (node.arguments[2].properties || []).some(p => p.key && p.key.name === 'signal')) say(node, 'the signal option', 90);
		if (called === 'push' && node.callee.object.property && node.callee.object.property.name === 'adoptedStyleSheets') say(node, 'adoptedStyleSheets.push()', 99);
		if (type === 'Identifier' && NAMES.has(node.name)) say(node, node.name, NAMES.get(node.name));
		if (type === 'MemberExpression' && !node.computed) {
			const owner = node.object.name || node.object.property && node.object.property.name, name = node.property.name;
			if (NAMES.has(owner + '.' + name)) say(node, owner + '.' + name, NAMES.get(owner + '.' + name));
			if (PROPERTIES.has(name)) say(node.property, name, PROPERTIES.get(name));
			if (/style$/i.test(owner) && KEYS.has(name)) say(node.property, name, KEYS.get(name));
		}
		if (called === 'animate') full(node, inner => { if (inner.type === 'Property' && KEYS.has(inner.key.name)) say(inner, inner.key.name, KEYS.get(inner.key.name)); });
		if (type === 'Literal' && typeof node.value === 'string') styles(node.raw, node.start);
		if (type === 'TemplateElement') styles(node.value.raw, node.start);
	});
}
"""
TOO_NEW = """class A { static { this.x = 1; } #y = 1; has(o) { return #y in o; } }
const a = [1].at(-1), b = Object.hasOwn({}, 'x'), c = structuredClone(a), d = /x/d, e = AbortSignal.timeout(5);
addEventListener('x', () => 1, { signal: e }); document.body.inert = true; document.body.style.scale = 2;
const css = `.a:is(.b) { aspect-ratio: 1; width: 5dvh; mask: none; color: color-mix(in srgb, red, blue) }`;"""
OLD_ENOUGH = """class A { #x = 1; static y = 2; #z() { return this?.x ?? 1; } }
const a = { at: 1 }; a.at ||= 2; 'a'.replaceAll('a', 'b'); [1, [2]].flat(); addEventListener('x', () => 1, { once: true });
const css = `.a { -webkit-mask: none; mask: none; inset: 0; gap: 1px } .a::-webkit-scrollbar { width: 0 } .a { scrollbar-width: none }`;"""


def newer_than_the_game(*files):
    run = subprocess.run([NODE, "--expose-internals", "-e", NEWER, *map(str, files)], check=False, capture_output=True, text=True, timeout=60)
    if "Cannot find module 'internal" in run.stderr:
        pytest.skip("this Node has no parser to lend")
    assert run.returncode == 0, run.stderr
    return run.stdout.splitlines()


@pytest.mark.skipif(not NODE, reason="needs Node to read the scripts")
def test_nothing_is_newer_than_the_games_browser(tmp_path):
    """It only knows names, so it can't tell whether something is used behind a check. See TOO_NEW for what it finds."""
    (tmp_path / "new.js").write_text(TOO_NEW)
    (tmp_path / "old.js").write_text(OLD_ENOUGH)
    assert len(newer_than_the_game(tmp_path / "new.js")) == 15
    assert newer_than_the_game(tmp_path / "old.js") == []
    ours = [*sorted(install.FILES.glob("*.js")), *(Path(__file__).parents[1] / "browser").glob("companion.js")]
    assert newer_than_the_game(*ours) == []
