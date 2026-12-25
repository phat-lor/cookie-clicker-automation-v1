"""The browser version against the real game code: one script, pasted into the page."""

import base64
import json
import re
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest
from real_game import BROWSER, RealGame, stopped_loop, until

from cookie_clicker_automation_v1.state import parse
from cookie_clicker_automation_v1.strategy import choose

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "browser"))
import build

ME = "CookieClickerAutomation"
STORE = "cookie clicker automation v1"
OUTPUTS = ("console.js", "cookie-clicker-automation-v1.user.js", "steam-mod/main.js")
THEMES = ("smoke", "clear", "frost", "honey")

# Small stand-ins for the shared feature files. They write down what the host does with them.
FAKES = {
    "vault": """
function makeVault(tell) {
	let copy = null;
	const points = [], log = window.vaultLog = [];
	return {
		list: () => points.slice(),
		keep(label) {
			log.push('keep');
			if (window.vaultRefuses) return null;
			points.unshift({ id: 'p' + points.length, time: Date.now(), label, cookies: Game.cookies });
			return points[0].id;
		},
		restore(id) { log.push('restore ' + id); Game.cookiesEarned += 1e12; return true; },
		sandboxed: () => copy !== null,
		enter() { log.push('enter'); if (window.vaultRefuses) return false; copy = Game.cookies; return true; },
		leave() { log.push('leave'); if (window.vaultSticks) return false; Game.cookies = copy; copy = null; return true; },
		lose() { copy = null; },
		stop() { log.push('stop'); return copy === null || this.leave(); },
		holdSteam(on) { log.push('hold ' + on); },
		releaseSteam(yes) { window.steamMayHaveThem = yes; }
	};
}""",
    "blatant": """
function makeBlatant(tell, vault) {
	const log = window.blatantLog = [];
	window.loseCopy = () => vault.lose();
	return {
		tier: 'blatant',
		catalogue: [
			{ id: 'blatant_rain', group: 'Golden cookies', label: 'Golden rain', help: 'One after the other.', type: 'toggle', default: false },
			{ id: 'blatant_speed', group: 'Time', label: 'Game speed', help: 'How fast it all runs.', type: 'range', default: 1, min: 1, max: 100, step: 1, unit: '×' },
			{ id: 'blatant_effect', group: 'Golden cookies', label: 'Effect', help: 'What they do.', type: 'choice', default: 'any',
				options: [{ value: 'any', label: 'Any' }, { value: 'frenzy', label: 'Frenzy' }] },
			{ id: 'blatant_gift', group: 'Free things', label: 'A gift', help: 'A few cookies.', type: 'action', default: null },
			{ id: 'blatant_all', group: 'Free things', label: 'Everything', help: 'All of it.', type: 'action', default: null, confirm: 'Really everything?' },
			{ id: 'blatant_garden', group: 'Free things', label: 'Ripe garden', help: 'At once.', type: 'action', default: null }
		],
		presets: [{ id: 'party', label: 'Party', help: 'Rain and speed.', values: { blatant_rain: true, blatant_speed: 5 } }],
		apply(values) { log.push('apply'); window.blatantValues = values; },
		act(id, value) { log.push('act ' + id); tell({ type: 'note', kind: 'info', text: 'Did ' + id }); return true; },
		tick(now) { window.blatantTicks = (window.blatantTicks || 0) + 1; if (window.trouble) throw new Error('trouble'); },
		unavailable: () => ({ blatant_garden: 'The garden is still locked.' }),
		stop() { log.push('stop'); }
	};
}""",
    "autopilot": """
function makeAutopilot(tell, vault) {
	const log = window.autoLog = [];
	return {
		tier: 'autopilot',
		catalogue: [
			{ id: 'auto_research', group: 'Grandmas', label: 'Do the research', help: 'As it comes.', type: 'toggle', default: false },
			{ id: 'auto_share', group: 'Grandmas', label: 'Share', help: 'Of the bank.', type: 'range', default: 20, min: 0, max: 100, step: 5, unit: '%' },
			{ id: 'blatant_smuggled', group: 'Grandmas', label: 'Wrong tier', help: 'Not for here.', type: 'toggle', default: false }
		],
		presets: [
			{ id: 'auto_all', label: 'Everything by itself', help: 'It decides.', confirm: 'It also ascends. Really?', values: { auto_research: true, auto_share: 50 } },
			{ id: 'auto_none', label: 'I decide', help: 'As it came.', values: { auto_research: false, auto_share: 20 } }
		],
		apply(values) { log.push('apply'); window.autoValues = values; window.autoTell = tell; },
		act: () => false,
		tick() { window.autoTicks = (window.autoTicks || 0) + 1; },
		unavailable: () => ({}),
		stop() { log.push('stop'); }
	};
}""",
    "insight": """
function makeInsight() {
	const start = Date.now();
	return { read: () => [
		{ id: 'golden', group: 'Soon', label: 'Golden cookie', value: 'Any moment', progress: 0.5, until: 100 - (Date.now() - start) / 1000, tone: 'wait', help: 'It varies.' },
		{ id: 'milk', group: 'Milk', label: 'Achievements', value: '5 of 622', progress: null, until: null, tone: null, help: 'More milk.' }
	] };
}""",
}

# Remembers every timer, worker, address and listener that the script makes, and what the page looked like before.
TRACE = """(() => {
	const mine = () => new Error().stack.includes('companion.js');
	const trace = window.trace = { timers: new Set(), workers: 0, everWorkers: 0, urls: 0, listeners: [] };
	for (const kind of ['Interval', 'Timeout']) {
		const set = window['set' + kind], clear = window['clear' + kind];
		window['set' + kind] = (run, ms) => {
			const own = mine(), id = set(() => { if (kind === 'Timeout') trace.timers.delete(id); run(); }, ms);
			if (own) trace.timers.add(id);
			return id;
		};
		window['clear' + kind] = id => { trace.timers.delete(id); clear(id); };
	}
	const Real = window.Worker;
	window.Worker = class extends Real {
		constructor(...given) { super(...given); trace.workers++; trace.everWorkers++; }
		terminate() { trace.workers--; super.terminate(); }
	};
	const make = URL.createObjectURL, drop = URL.revokeObjectURL;
	URL.createObjectURL = thing => { trace.urls++; return make.call(URL, thing); };
	URL.revokeObjectURL = url => { trace.urls--; drop.call(URL, url); };
	const add = EventTarget.prototype.addEventListener, remove = EventTarget.prototype.removeEventListener;
	const outside = target => [window, document, document.body, null, undefined].includes(target);
	EventTarget.prototype.addEventListener = function (type, act, how) {
		if (outside(this) && mine()) trace.listeners.push([type, act]);
		return add.call(this, type, act, how);
	};
	EventTarget.prototype.removeEventListener = function (type, act, how) {
		trace.listeners = trace.listeners.filter(known => known[0] !== type || known[1] !== act);
		return remove.call(this, type, act, how);
	};
	const owners = () => [Game, Storage.prototype, Date, Math, Game.shimmer.prototype, Game.Upgrade.prototype,
		...Object.values(Game.Objects), ...Object.values(Game.Upgrades), ...Object.values(Game.shimmerTypes)];
	const functions = () => owners().map(owner => Object.fromEntries(Object.getOwnPropertyNames(owner)
		.filter(key => typeof Object.getOwnPropertyDescriptor(owner, key).value === 'function').map(key => [key, owner[key]])));
	const before = functions();
	window.changedFunctions = () => {
		const now = functions();
		// The game makes some of its functions anew when it loads a save, but they read the same.
		return [...new Set(before.flatMap((old, i) => [...Object.keys(old), ...Object.keys(now[i])].filter(key => String(old[key]) !== String(now[i][key]))))];
	};
	window.bodyBefore = document.body.children.length;
	window.globals = new Set([...Object.getOwnPropertyNames(window), 'globals']);
})(); 1"""


class Page(RealGame):
    """The real game with the script in it, and a hand to use its panel with."""

    def __init__(self, parts=None):
        super().__init__(0, "x", "// no mod")
        self.script = build.outputs(parts)["console.js"] + "\n//# sourceURL=companion.js"
        self.calm()

    def calm(self):
        """No first questions, no notes and no season, so that nothing happens by itself."""
        self.js("Game.ClosePrompt(); Game.CloseNotes(); Game.prefs.autosave = 0; Game.season = Game.baseSeason = '';"
                "Game.killShimmers(); window.problems = []; const warn = console.warn;"
                "console.warn = (...words) => { problems.push(words.map(w => w && w.stack || String(w)).join(' ')); warn(...words); }; 1")

    def start(self, **settings):
        if settings:
            self.js(f"localStorage.setItem('{STORE}', JSON.stringify({{settings: {json.dumps(settings)}}})); 1")
        self.js(self.script + "\n;1")

    def stop(self):
        self.js(f"window.{ME} && {ME}.stop(); localStorage.removeItem('{STORE}'); 1")

    def fresh(self, **settings):
        """Start over with nothing owned and only these settings."""
        self.stop()
        self.js("Game.Reset(1); for (const me of Object.values(Game.Objects)) me.level = 0; for (const me of Object.values(Game.Upgrades)) me.bought = me.unlocked = 0;"
                "for (const me of Object.values(Game.Achievements)) me.won = 0; Game.goldenClicks = Game.cookiesReset = Game.cookiesEarned = Game.lumps = Game.prestige = Game.santaLevel = Game.dragonLevel = Game.AchievementsOwned = 0; Game.lumpsTotal = -1; Game.killBuffs(); Game.ClosePrompt(); Game.CloseNotes(); Game.killShimmers(); Game.season = Game.baseSeason = '';"
                "Game.buyMode = 1; Game.buyBulk = 1; Game.storeBulkButton(-1); problems.length = 0; 1")
        self.start(**settings)

    @property
    def status(self):
        return self.js(f"{ME}.status()")

    @property
    def problems(self):
        return self.js("problems")

    @property
    def log(self):
        return [event["text"] for event in self.status["events"]]

    def set(self, **settings):
        return self.js(f"{ME}.set({json.dumps(settings)})")

    def own(self, **buildings):
        self.js("".join(f"Game.Objects[{json.dumps(name)}].getFree({n});" for name, n in buildings.items())
                + "Game.recalculateGains = 1; 1")
        until(lambda: not self.js("Game.recalculateGains"))

    # The panel

    def find(self, query):
        return f"document.querySelector('cookie-clicker-automation').shadowRoot.querySelector({json.dumps(query)})"

    def words(self, query=".panel"):
        return self.js(f"{self.find(query)}.innerText")

    def press(self, words):
        """Press the visible control with these words or this name. A question comes before anything under it."""
        done = self.js("""(() => {
			const root = document.querySelector('cookie-clicker-automation').shadowRoot, place = root.querySelector('.sheet') || root;
			const name = el => [el.getAttribute('aria-label'), el.textContent.trim().replace(/\\d+( on)?$|None yet$/, '')];
			const el = [...place.querySelectorAll('button, label')].find(el => el.getClientRects().length && name(el).includes(WORDS));
			if (el) (el.querySelector('input') || el).click();
			return !!el;
		})()""".replace("WORDS", json.dumps(words)))
        assert done, f"nothing called {words}"

    def question(self):
        """Wait until the panel asks about a purchase, and say which one."""
        until(lambda: self.js(f"{self.find('.next .strong')}.getClientRects().length > 0"))
        return self.status["next"]["name"]

    def middle(self, query):
        return self.js(f"(() => {{ const b = {self.find(query)}.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }})()")

    def mouse(self, kind, x, y, **more):
        self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, **{"button": "left", "clickCount": 1, **more})

    def click(self, x, y):
        self.mouse("mouseMoved", x, y, button="none")
        self.mouse("mousePressed", x, y)
        self.mouse("mouseReleased", x, y)

    def drag(self, start, end):
        self.mouse("mousePressed", *start)
        for i in range(1, 6):
            self.mouse("mouseMoved", *(a + (b - a) * i / 5 for a, b in zip(start, end)), buttons=1)
        self.mouse("mouseReleased", *end)

    def key(self, code, key=None, shift=False, ctrl=False, text=None):
        number = {"Tab": 9, "Enter": 13, "Escape": 27, "Backspace": 8, "Space": 32}.get(code) or ord(code[-1])
        given = {"code": code, "key": key or code, "windowsVirtualKeyCode": number, "modifiers": 8 * shift + 2 * ctrl}
        self.call("Input.dispatchKeyEvent", type="keyDown", **given, **({"text": text} if text else {}))
        self.call("Input.dispatchKeyEvent", type="keyUp", **given)

    def size(self, width, height):
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)
        time.sleep(0.4)

    def place(self):
        return self.js(f"(() => {{ const b = {self.find('.panel')}.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }})()")

    def picture(self):
        """What is on the screen, as rows of blue, green and red."""
        cv2, np = pytest.importorskip("cv2"), pytest.importorskip("numpy")
        shot = base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"])
        return cv2.imdecode(np.frombuffer(shot, np.uint8), cv2.IMREAD_COLOR)


def session_of(parts):
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    page = Page(parts)
    yield page
    page.close()


@pytest.fixture(scope="module")
def shared():
    yield from session_of({})


@pytest.fixture
def page(shared):
    """The fair tier by itself, with nothing owned."""
    shared.fresh()
    yield shared
    assert shared.problems == []


@pytest.fixture(scope="module")
def shared_suite():
    yield from session_of(FAKES)


@pytest.fixture
def suite(shared_suite):
    """With the stand-ins for the shared feature files."""
    shared_suite.js("window.trouble = window.vaultRefuses = window.vaultSticks = window.blatantTicks = window.autoTicks = 0; delete window.blatantValues; 1")
    shared_suite.fresh()
    yield shared_suite


# The files


def test_every_version_is_up_to_date():
    for name, text in build.outputs().items():
        assert (ROOT / "browser" / name).read_text(encoding="utf-8") == text, f"{name}: run python browser/build.py"


def test_joins_the_parts_like_the_mod_does():
    from cookie_clicker_automation_v1 import install

    assert [f"{name}.js" for name in build.PARTS] == list(install.PARTS)


def test_the_userscript_only_runs_on_the_official_pages():
    head = build.outputs({})["cookie-clicker-automation-v1.user.js"].split("==/UserScript==")[0]
    assert re.findall(r"@match\s+(\S+)", head) == ["*://orteil.dashnet.org/cookieclicker/", "*://cookieclicker.eu/cookieclicker/"]
    assert re.findall(r"@grant\s+(\S+)", head) == ["none"]
    assert not re.search(r"@(update|download|require|resource|include|connect)", head)


@pytest.mark.parametrize("name", OUTPUTS)
def test_talks_to_nobody(name):
    code = build.outputs()[name]
    assert not re.search(r"\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource|importScripts|\bimport\(", code)
    addresses = set(re.findall(r"https?://[^/'\"`\s]+|\*://[^/\s]+", code))
    assert addresses <= {"http://www.w3.org", "*://orteil.dashnet.org", "*://cookieclicker.eu"}


def test_the_steam_mod_describes_itself():
    info = json.loads(build.outputs({})["steam-mod/info.txt"])
    assert info["AllowSteamAchievs"] == 1 and info["ID"] == "cookie clicker automation v1 stand alone"


# Starting and stopping


def test_pasting_twice_replaces_the_first_copy():
    page = Page({})
    try:
        page.js(TRACE)
        page.start(rate=20)
        page.js(f"window.first = {ME}; 1")
        page.start()
        time.sleep(3)
        assert page.js(f"document.querySelectorAll('cookie-clicker-automation').length === 1 && first !== {ME}")
        assert page.js("[trace.everWorkers, trace.workers]") == [2, 1]
        assert page.status["rate"] == pytest.approx(20, abs=3)
        assert page.js("first.stop(); document.querySelectorAll('cookie-clicker-automation').length") == 1
    finally:
        page.close()


@pytest.mark.parametrize("parts", [{}, FAKES, None], ids=["alone", "with stand-ins", "with the real parts"])
def test_stops_without_a_trace(parts):
    page = Page(parts)
    try:
        page.js("Game.LoadSave(Game.WriteSave(1)); Game.ClosePrompt(); 1")  # the game leaves a few names on the window by itself
        page.js(TRACE)
        page.start()
        page.own(Cursor=10)
        for name in page.js(f"[...{page.find('nav')}.querySelectorAll('button')].map(b => b.innerText)"):
            page.press(name)
            time.sleep(0.3)
        page.js(f"{ME}.blatant(true)")
        time.sleep(1)
        assert page.js("trace.timers.size > 0 && trace.workers === 1 && trace.listeners.length > 0")
        page.js(f"{ME}.stop(); 1")
        time.sleep(0.5)
        assert page.js("[trace.timers.size, trace.workers, trace.urls, trace.listeners.length]") == [0, 0, 0, 0]
        new = page.js("Object.getOwnPropertyNames(window).filter(name => !globals.has(name))")
        assert new == [] or parts is FAKES  # the stand-ins write things down on the window
        assert page.js("[document.body.children.length - bodyBefore, changedFunctions(), Game.sortedMods.length, Object.values(Game.modHooks).flat().length]") == [0, [], 0, 0]
        left = [key for key in page.js("Object.keys(localStorage)") if not key.startswith("CookieClicker")]
        assert all(key.startswith(STORE) for key in left)
        assert page.problems == []
    finally:
        page.close()


def test_touches_nothing_when_the_real_game_cannot_come_back():
    """The vault keeps the save locked then, and starts the page again. A new copy has to wait for that."""
    page = Page(FAKES)
    try:
        page.start()
        page.js(f"{ME}.blatant(true); window.vaultSticks = 1; window.log = vaultLog; window.first = {ME}; 1")
        page.js(page.script + "\n;1")
        assert page.js(f"typeof {ME}") == "undefined" and page.js("log.slice(-2)") == ["stop", "leave"]
        clicks = page.js("Game.cookieClicks")
        time.sleep(1)
        assert page.js("Game.cookieClicks") == clicks and page.js("document.querySelectorAll('cookie-clicker-automation').length") == 1
        assert page.problems == []
    finally:
        page.close()


def test_the_vault_stops_after_the_parts(suite):
    suite.js(f"{ME}.blatant(true); window.order = []; for (const [name, log] of [['blatant', blatantLog], ['vault', vaultLog]]) log.push = word => order.push(name + ' ' + word); 1")
    assert suite.js(f"{ME}.stop()") is True
    assert suite.js("order") == ["blatant stop", "vault stop", "vault leave"]
    suite.start()


def test_forgets_after_a_stop_too(page):
    page.set(rate=33)
    page.js(f"window.kept = {ME}; kept.stop(); 1")
    assert page.js(f"JSON.parse(localStorage.getItem('{STORE}')).settings.rate") == 33
    page.js("kept.forget(); 1")
    assert page.js(f"localStorage.getItem('{STORE}')") is None
    page.start()


def test_forgets_everything_when_asked(page):
    page.set(rate=33)
    assert page.js(f"!!localStorage.getItem('{STORE}')")
    page.js(f"{ME}.forget(); 1")
    assert page.js(f"localStorage.getItem('{STORE}')") is None and page.js(f"typeof {ME}") == "undefined"


def test_steps_aside_for_the_python_version(page):
    page.js(f"Game.mods['{STORE}'] = {{}}; 1")
    try:
        until(lambda: page.js(f"typeof {ME}") == "undefined")
        assert page.js("document.querySelector('cookie-clicker-automation')") is None
        page.start()
        assert page.js(f"typeof {ME}") == "undefined"
    finally:
        page.js(f"delete Game.mods['{STORE}']; 1")


def test_does_not_register_as_a_mod(page):
    """The web game gives the "Third-party" achievement for that."""
    assert page.js("[Game.sortedMods.length, Game.HasAchiev('Third-party')]") == [0, 0]


# Clicking and catching


@pytest.mark.parametrize("rate", [1, 10, 45])
def test_clicks_at_the_chosen_pace(page, rate):
    page.set(rate=rate, buying="off")
    time.sleep(1.2)
    before, start = page.js("[Game.cookieClicks, performance.now()]")
    time.sleep(5)
    after, end = page.js("[Game.cookieClicks, performance.now()]")
    real = (after - before) / (end - start) * 1000
    assert real == pytest.approx(rate, rel=0.04, abs=0.4)
    assert page.status["rate"] == pytest.approx(rate, rel=0.1, abs=0.6)


def test_makes_up_for_a_stall_but_not_for_a_long_one(page):
    page.set(rate=40, buying="off")
    time.sleep(1)
    stall = "const end = Date.now() + LONG; while (Date.now() < end) {} 1"
    for stalled, owed in ((1, 40), (5, 80)):
        before = page.js("Game.cookieClicks")
        page.js("{" + stall.replace("LONG", str(stalled * 1000)) + "}")
        time.sleep(0.2)
        assert page.js("Game.cookieClicks") - before == pytest.approx(owed + 8, abs=12)


def test_only_clicking_brings_cookies_in(page):
    page.set(buying="off", rate=30)
    time.sleep(2)
    page.js(f"{ME}.pause(); 1")
    earned, clicks = page.js("[Game.cookiesEarned, Game.cookieClicks]")
    assert earned == clicks > 30
    time.sleep(1)
    assert page.js("Game.cookiesEarned") == earned


def test_pauses(page):
    page.js(f"{ME}.pause(); new Game.shimmer('golden', {{noWrath: true, type: 'multiply cookies'}}); 1")
    page.own(Cursor=1)
    page.js("Game.cookies = 1e4; 1")
    clicks = page.js("Game.cookieClicks")
    time.sleep(1.5)
    assert page.js("[Game.cookieClicks, Game.shimmers.length, Game.Objects.Grandma.amount]") == [clicks, 1, 0]


def test_keeps_the_players_own_click(page):
    """The game forgets a click on something else as soon as the big cookie is clicked."""
    page.set(rate=45)
    kept = page.js("""new Promise(done => {
		let kept = 0, looks = 0;
		const timer = setInterval(() => {
			const frame = Game.T;
			Game.Click = 1;
			setTimeout(() => { if (Game.T === frame) { looks++; kept += Game.Click; } if (looks === 15) { clearInterval(timer); done(kept); } }, 25);
		}, 70);
	})""")
    assert kept == 15


def test_catches_what_is_switched_on(page):
    page.set(buying="off")
    page.js("for (const [kind, how] of [['golden', {noWrath: true, type: 'multiply cookies'}], ['reindeer', {}], ['golden', {wrath: true, type: 'ruin cookies'}]]) new Game.shimmer(kind, how); 1")
    until(lambda: page.js("Game.shimmers.length") == 1)
    time.sleep(0.6)
    assert page.js("Game.shimmers.map(s => s.wrath)") == [1]
    assert {k: v for k, v in page.status["counts"].items() if k != "big cookie"} == {"golden cookie": 1, "reindeer": 1}
    page.js("Game.killBuffs(); 1")
    page.set(wrath=True)
    until(lambda: page.js("Game.shimmers.length") == 0)
    assert page.status["counts"]["wrath cookie"] == 1


def test_catches_a_reindeer_that_the_game_sends(page):
    page.js("Game.season = Game.baseSeason = 'christmas'; const kind = Game.shimmerTypes.reindeer; kind.time = kind.maxTime = 100; kind.minTime = 1; 1")
    until(lambda: page.js("Game.reindeerClicked") == 1)
    assert "Caught a reindeer" in page.log


def test_never_catches_the_same_one_twice(page):
    """2.053 pays again when something keeps a cookie on the screen."""
    page.js("window.pops = 0; const s = new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); s.pop = () => { pops++; }; 1")
    time.sleep(1.5)
    assert page.js("pops") == 1


def test_gives_the_player_the_first_go(page):
    """Golden and wrath cookies wait until their last four seconds. A reindeer never does."""
    page.set(golden_first=True, wrath=True)
    page.js("for (const [kind, how] of [['golden', {noWrath: true, type: 'multiply cookies'}], ['golden', {wrath: true, type: 'ruin cookies'}], ['reindeer', {}]]) new Game.shimmer(kind, how); 1")
    until(lambda: page.js("Game.shimmers.length") == 2)
    time.sleep(1)
    assert page.js("Game.shimmers.map(s => s.type)") == ["golden", "golden"]
    page.js("for (const s of Game.shimmers) s.life = 5 * Game.fps; 1")
    time.sleep(0.4)
    assert page.js("Game.shimmers.length") == 2
    until(lambda: page.js("Game.shimmers.length") == 0, 3)
    assert {k: v for k, v in page.status["counts"].items() if "cookie" in k and "big" not in k} == {"golden cookie": 1, "wrath cookie": 1}


def test_does_not_wait_for_the_player_when_time_goes_in_leaps(page):
    """A slow hidden tab can live through five seconds in one go, which is longer than the last four."""
    page.set(golden_first=True)
    time.sleep(0.5)
    with stopped_loop(page):
        page.js("""{ const cookie = new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); cookie.life = 11 * Game.fps; }
            window.leap = () => { for (let i = 0; i < 5 * Game.fps; i++) Game.Logic(); Game.time = Date.now(); }; leap(); 1""")
        time.sleep(0.6)
        assert page.js("Game.shimmers.length") == 0 and page.status["counts"]["golden cookie"] == 1


def test_leaves_the_veil_and_holobore_alone(page):
    page.js("""for (const name of ['Shimmering veil', 'Shimmering veil [off]']) Game.Upgrades[name].bought = 1;
		new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); 1""")
    time.sleep(0.5)
    clicks = page.js("Game.cookieClicks")
    time.sleep(1.2)
    assert page.js("[Game.cookieClicks, Game.shimmers.length, Game.Has('Shimmering veil [off]')]") == [clicks, 1, 1]
    assert page.status["state"] == "veil"
    page.js("""for (const name of ['Shimmering veil', 'Shimmering veil [off]']) Game.Upgrades[name].bought = 0;
		window.gods = Game.hasGod; Game.hasGod = god => god === 'asceticism' ? 1 : 0; 1""")
    try:
        time.sleep(1)
        assert page.js("Game.shimmers.length") == 1 and page.js("Game.cookieClicks") > clicks
    finally:
        page.js("Game.hasGod = window.gods; 1")
    until(lambda: page.js("Game.shimmers.length") == 0)


def test_catches_fortunes_only_in_plain_sight(page):
    news = """Game.Ticker = 'WORDS'; Game.TickerEffect = {type: 'fortune', sub: 'fortuneCPS'}; Game.TickerAge = 9999; Game.TickerDraw(); 1"""
    page.js("Game.cookies = 1000; " + news.replace("WORDS", "help me!"))
    time.sleep(1.5)
    assert page.js("Game.TickerEffect.type") == "fortune"
    clicked = page.js("Game.TickerClicks")
    page.js(news.replace("WORDS", '<span class="fortune">A fortune</span>'))
    until(lambda: page.js("Game.TickerEffect") == 0)
    assert page.js("Game.TickerClicks") == clicked + 1 and page.status["counts"]["fortune"] == 1


def test_harvests_only_ripe_lumps_and_never_spends_them(page):
    page.js("""Game.lumpsTotal = Game.lumps = 5; Game.lumpCurrentType = 0; Game.computeLumpTimes();
		Game.lumpT = Date.now() - Game.lumpRipeAge + 60000; 1""")
    time.sleep(6)
    assert page.js("Game.lumps") == 5
    page.js("Game.lumpT = Date.now() - Game.lumpRipeAge - 1000; 1")
    until(lambda: page.js("Game.lumps") == 6)
    assert page.status["counts"]["lump"] == 1 and page.js("Date.now() - Game.lumpT") < 7000
    time.sleep(1)
    assert page.js("[Game.lumps, Game.Objects.Cursor.level]") == [6, 0]


def test_opens_presents_quietly_and_within_the_reserve(page):
    page.set(buying="ask", reserve_minutes=10)
    page.own(Cursor=100)
    page.js("Game.cookies = Game.cookiesPs * 300; Game.Unlock('A festive hat'); Game.Upgrades['A festive hat'].earn(); 1")
    time.sleep(5.5)
    assert page.js("Game.santaLevel") == 0
    page.js("Game.cookies *= 10; 1")
    page.set(buying="off")
    time.sleep(5.5)
    assert page.js("Game.santaLevel") == 0 and "Not now" in page.words()
    page.set(buying="ask")
    until(lambda: page.js("Game.santaLevel") > 0)
    assert page.js("Game.specialTab") == "" and "onScreen" not in page.js("l('specialPopup').className")
    assert page.status["counts"]["present"] >= 1


def test_santa_waits_until_his_gifts_are_bought(page):
    """Every level makes all of them three times as expensive."""
    page.js("Game.baseSeason = Game.season = 'christmas'; Game.Unlock('Increased merriness'); Game.Upgrades['A festive hat'].unlocked = Game.Upgrades['A festive hat'].bought = 1; 1")
    page.own(Grandma=1)
    page.set(buy_buildings=False, big_cookie=False)
    page.js("Game.cookies = 2000; 1")
    time.sleep(8)
    assert page.js("Game.santaLevel") == 0 and page.status["next"]["name"] == "Increased merriness"
    page.js("Game.cookies = 3000; 1")
    until(lambda: page.js("Game.Has('Increased merriness')"), 3)
    until(lambda: page.js("Game.santaLevel") == 1, 12)


# Buying


@pytest.mark.parametrize("mode,bulk", [(1, 10), (1, 100), (-1, 1), (-1, 100), (-1, -1)])
def test_buys_one_whatever_the_store_is_set_to(page, mode, bulk):
    page.set(buying="ask", buy_upgrades=False, big_cookie=False)
    page.own(Cursor=5)
    page.js(f"Game.cookies = 1000; Game.buyMode = {mode}; Game.buyBulk = {bulk}; Game.storeBulkButton(-1); 1")
    page.question()
    name, owned = page.status["next"]["name"], page.js("Object.fromEntries(Object.values(Game.Objects).map(b => [b.name, b.amount]))")
    page.press("Buy")
    assert page.js("Object.fromEntries(Object.values(Game.Objects).map(b => [b.name, b.amount]))") == {**owned, name: owned[name] + 1}
    assert page.js("[Game.buyMode, Game.buyBulk]") == [mode, bulk]
    time.sleep(0.3)
    shown = "getSumPrice(Game.buyBulk)" if mode == 1 else "getReverseSumPrice(Game.buyBulk === -1 ? 1000 : Game.buyBulk)"
    assert page.js(f"Object.values(Game.Objects).every(b => b.bulkPrice === b.{shown})")


def test_buys_by_itself(page):
    page.js("Game.cookies = 1e5; 1")
    until(lambda: page.js("Game.BuildingsOwned") > 5, 12)
    assert page.status["counts"]["bought"] >= 5 and any(text.startswith("Bought ") for text in page.log)


@pytest.mark.parametrize("hidden", [False, True], ids=["in sight", "minimized"])
@pytest.mark.parametrize("rate", [1, 7, 45])
def test_buys_up_to_ten_things_a_second(page, rate, hidden):
    page.set(rate=rate)
    page.minimize(hidden)
    try:
        time.sleep(1.5)
        page.js("Game.cookies = 1e30; 1")
        time.sleep(0.5)
        start = page.js("[Date.now(), Game.BuildingsOwned + Game.UpgradesOwned]")
        time.sleep(3)
        now, bought = page.js("[Date.now(), Game.BuildingsOwned + Game.UpgradesOwned]")
        pace = (bought - start[1]) / (now - start[0]) * 1000
        print(f"{rate} clicks a second: {pace:.1f} purchases a second")
        assert 5 < pace < 11.5
    finally:
        page.minimize(False)


def test_buys_as_soon_as_it_can_pay(page):
    """It plans once a second, but a full bank doesn't wait for that."""
    page.set(big_cookie=False)
    waits = []
    for n in range(5):
        page.js("Game.cookies = 0; 1")
        time.sleep(1.2 + n * 0.13)
        page.js("Game.cookies = 15 * Math.pow(1.15, Game.Objects.Cursor.amount) + 1; window.paid = Date.now(); window.owned = Game.BuildingsOwned; 1")
        until(lambda: page.js("Game.BuildingsOwned > owned"), 2)
        waits.append(page.js("Date.now() - paid"))
    assert max(waits) < 450, waits


def test_a_burst_of_purchases_shares_a_line(page):
    page.js("Game.cookies = 1e30; 1")
    time.sleep(3)
    page.js("Game.cookies = 0; 1")
    lines = [text for text in page.log if text.startswith("Bought")]
    assert len(lines) == 1 and re.fullmatch(r"Bought \d+ things, last .+ for .+", lines[0]), lines
    assert int(lines[0].split()[1]) == page.status["counts"]["bought"] > 15
    # Long ones wrap, and take the room of older ones.
    page.set(reminders=False)
    time.sleep(0.4)
    news = page.find(".news")
    assert page.js(f"[...{news}.children].every(li => li.firstChild.scrollWidth <= li.firstChild.clientWidth + 1)") and page.js(f"{news}.offsetHeight") <= 52


def test_the_pace_leaves_buying_off(page):
    page.set(buying="off")
    for name, rate in (("Cozy", 5), ("Fast", 40), ("Balanced", 10)):
        page.press(name)
        assert (page.status["settings"]["rate"], page.status["settings"]["buying"]) == (rate, "off")
        assert page.js(f"{page.find('.choice [aria-checked=true], .choice input:checked')} !== null")
    page.set(buying="auto")
    page.press("Cozy")
    assert page.status["settings"]["buying"] == "ask"


def test_asks_first_when_told_to(page):
    page.js("Game.cookies = 1e4; 1")
    page.set(buying="ask")
    page.question()
    owned = page.js("Game.BuildingsOwned + Game.UpgradesOwned")
    time.sleep(1.5)
    assert page.js("Game.BuildingsOwned + Game.UpgradesOwned") == owned
    offered = page.status["next"]["name"]
    page.press("Skip")
    assert "Skipped" in page.words(".next")
    until(lambda: "Skipped" not in page.words(".next"))
    assert page.question() != offered
    page.press("Buy")
    assert page.js("Game.BuildingsOwned + Game.UpgradesOwned") == owned + 1 and "Bought" in page.words(".next")


@pytest.mark.parametrize("gap", [0, 0.35])
def test_two_quick_presses_buy_once(page, gap):
    page.set(buying="ask", buy_upgrades=False, big_cookie=False)
    page.js("Game.cookies = 1e5; 1")
    page.question()
    page.press("Buy")
    time.sleep(gap)
    page.js(f"{page.find('.next .strong')}.click(); 1")
    time.sleep(0.3)
    assert page.js("Game.BuildingsOwned") == 1
    page.question()
    page.press("Buy")
    assert page.js("Game.BuildingsOwned") == 2


def test_a_question_stays_until_it_is_answered(page):
    """A button must never change under the pointer."""
    page.set(buying="ask", big_cookie=False)
    page.js("Game.cookies = 1000; 1")
    asked = page.question()
    page.own(Factory=30, Mine=30)
    page.js("Game.cookies = 1e9; 1")
    better = page.js(f"{ME}.advice()[0].name")
    assert better != asked
    for act in (f"{ME}.pause()", f"{ME}.start()", "1"):
        page.js(f"{act}; 1")
        time.sleep(1.3)
        assert page.status["next"]["ask"] and page.status["next"]["name"] == asked
    page.press("Buy")
    until(lambda: "Bought" not in page.words(".next"))
    assert page.question() != asked


def test_start_changes_no_offer(page):
    """It plans with the chosen pace while paused, too."""
    page.js(f"{ME}.pause(); Game.cookies = 0; 1")
    page.own(Cursor=5, Grandma=5)
    page.js("Game.Unlock(['Reinforced index finger', 'Plastic mouse']); Game.RebuildUpgrades(); 1")
    page.set(rate=40)
    offers = page.js(f"{ME}.advice()")
    assert offers[0]["name"] == "Reinforced index finger"  # worth it for the clicks
    page.set(buying="ask")
    page.js(f"{ME}.start(); 1")
    assert page.js(f"{ME}.advice()") == offers
    page.set(big_cookie=False)
    assert page.js(f"{ME}.advice()")[0]["name"] != "Reinforced index finger"


def test_asks_before_big_buys_only(page):
    page.set(ask_big=True)
    page.own(Cursor=1)
    page.js("Game.cookies = 150; 1")
    assert page.question() == "Grandma"  # the first of its kind
    page.press("Buy")
    page.js("Game.cookies = 400; 1")
    until(lambda: page.js("Game.BuildingsOwned") > 2)


def test_keeps_the_reserve(page):
    page.own(Farm=20)
    page.set(reserve_minutes=5, big_cookie=False)
    page.js("Game.cookies = Game.unbuffedCps * 300 + 50; 1")
    time.sleep(2.5)
    assert page.js("Game.cookies >= Game.unbuffedCps * 300")
    page.js("Game.cookies = Game.unbuffedCps * 300 + 20000; 1")
    until(lambda: page.status["counts"].get("bought", 0) > 1)
    assert page.js("Game.cookies >= Game.unbuffedCps * 290")


def test_fills_the_bank_for_lucky_cookies(page):
    """Out of the box. Better golden cookies are worth more than one full Lucky, so those don't wait for it."""
    page.set(big_cookie=False, buy_upgrades=False)
    page.js("Game.goldenClicks = 80; for (const me of Object.values(Game.Objects)) { me.amount = me.bought = 150; me.free = 0; } Game.recalculateGains = 1; 1")
    until(lambda: not page.js("Game.recalculateGains"))
    best = page.js(f"{ME}.advice()[0]")
    assert best["payback"] > 7100
    page.js(f"Game.cookies = {best['price']} + 5900 * Game.unbuffedCps; 1")
    time.sleep(1.5)
    assert page.status["counts"].get("bought") is None and "Lucky cookies first. Ready in about" in page.status["next"]["detail"]
    page.set(buy_upgrades=True, buy_buildings=False)
    page.js("Game.cookies = Game.Upgrades['Lucky day'].getPrice() + Game.unbuffedCps; Game.Unlock('Lucky day'); 1")
    until(lambda: page.js("Game.Has('Lucky day')"))
    page.set(buy_buildings=True, buy_upgrades=False, lucky_bank=False)
    page.js(f"Game.cookies = {best['price']} * 2; 1")
    until(lambda: page.status["counts"]["bought"] > 1)


def test_leaves_the_gardener_something_to_spend(page):
    """An hour of income, but only with a garden, and not while buying still pays off faster than that."""
    page.js(f"{ME}.pause(); 1")
    page.set(big_cookie=False, buy_upgrades=False, lucky_bank=False, extras={"auto_garden": True})
    page.own(Farm=20)
    page.js("Game.Objects.Farm.level = 1; Game.LoadMinigames(); 1")
    until(lambda: page.js("!!Game.isMinigameReady(Game.Objects.Farm)"))
    page.js("Game.cookies = Game.unbuffedCps * 3000; 1")
    until(lambda: (page.status["next"] or {}).get("ready"))
    page.js("for (const me of Object.values(Game.Objects)) { me.amount = me.bought = 150; me.free = 0; } Game.recalculateGains = 1; 1")
    time.sleep(1.5)
    page.js("Game.cookies = Game.unbuffedCps * 3500; 1")
    assert not page.status["next"]["ready"] and page.status["next"]["detail"].startswith("Keeps an hour of income for the garden. Ready in about")
    page.js("Game.cookies = Game.unbuffedCps * 3700; 1")
    assert page.status["next"]["ready"]
    page.js("Game.Objects.Farm.level = 0; Game.cookies = Game.unbuffedCps * 3500; 1")  # no garden
    assert page.status["next"]["ready"]


def test_waits_while_the_game_asks_something(page):
    page.js("Game.cookies = 1e4; Game.Prompt('Well?', ['Yes']); 1")
    time.sleep(1.5)
    assert page.js("Game.BuildingsOwned") == 0 and "window" in page.status["next"]["detail"]
    page.js("Game.ClosePrompt(); 1")
    until(lambda: page.js("Game.BuildingsOwned") > 0)


# What the advice is based on

RICH = """
	for (const me of Object.values(Game.Objects)) { me.getFree(60 + me.id); me.level = 3; }
	for (const name of ['Heavenly chip secret', 'Kitten helpers', 'Kitten workers', 'Thousand fingers', 'Million fingers', 'Plastic mouse',
		'Farmer grandmas', 'Future almanacs', 'Cookie egg', 'Aura gloves', "Santa's milk and cookies", 'Milkhelp&reg; lactose intolerance relief tablets']) Game.Upgrades[name].bought = 1;
	Game.prestige = 5000; Game.heavenlyPower = 1; Game.santaLevel = 6; Game.lumps = 20; Game.AchievementsOwned = 240; Game.cookiesEarned = 1e18;
	for (const me of Object.values(Game.Upgrades)) if ((me.pool === '' || me.pool === 'cookie') && !me.bought) me.unlocked = 1;
	Game.RebuildUpgrades(); Game.CalculateGains(); 1"""

COMPARE = """(() => {
	const total = () => { Game.CalculateGains(); return Game.cookiesPs + RATE * Game.mouseCps(); };
	const wrong = [], now = total();
	let compared = 0;
	for (const offer of CookieClickerAutomation.advice()) {
		if (offer.guess) continue;
		const thing = offer.kind === 'building' ? Game.Objects[offer.name] : Game.Upgrades[offer.name], field = offer.kind === 'building' ? 'amount' : 'bought';
		thing[field]++;
		const real = total() - now;
		thing[field]--;
		compared++;
		if (Math.abs(real - offer.gain) > Math.abs(real) * 1e-6 + now * 1e-9) wrong.push([offer.name, offer.gain, real]);
	}
	total();
	return [wrong, compared];
})()"""


@pytest.mark.parametrize("god", ["", "labor", "mother"])
@pytest.mark.parametrize("rate", [0, 25])
def test_advice_agrees_with_the_games_own_sums(page, rate, god):
    """Gives each thing for real and lets the game count, then compares."""
    page.set(buying="ask", rate=rate or 1, big_cookie=rate > 0, presents=False)
    page.js("window.win = Game.Win; Game.Win = () => {}; window.gods = Game.hasGod; 1")
    if god:
        page.js(f"Game.hasGod = god => god === '{god}' ? 2 : 0; 1")
    try:
        page.js(RICH)
        wrong, compared = page.js(COMPARE.replace("RATE", str(rate)))
        assert wrong == [] and compared > 500
    finally:
        page.js("Game.Win = window.win; Game.hasGod = window.gods; 1")


# Makes a bakery like a player's: buildings that were paid for, what those open and win, and some of the upgrades bought.
BAKERY = """window.bakery = (amounts, share, golden, seed, heavenly = []) => {
	let dice = seed;
	const luck = () => (dice = (dice * 16807 + 11) % 2147483647) / 2147483647;
	Game.killBuffs();
	for (const me of Object.values(Game.Upgrades)) me.bought = me.unlocked = +heavenly.includes(me.name);
	for (const me of Object.values(Game.Achievements)) me.won = +Game.CpsAchievements.includes(me);
	Game.AchievementsOwned = Game.CpsAchievements.length;
	Game.goldenClicks = golden;
	Game.ObjectsById.forEach((me, i) => { me.amount = me.bought = me.highest = amounts[i] || 0; me.free = me.level = 0; });
	for (const me of Game.ObjectsById) if (me.amount) me.buyFunction();
	for (const [name, clicks] of [['Lucky day', 7], ['Serendipity', 27], ['Get lucky', 77]]) if (golden >= clicks) Game.Unlock(name);
	for (const name of ['Kitten helpers', 'Kitten workers', 'Plain cookies', 'Sugar cookies', 'Plastic mouse', 'Iron mouse']) Game.Unlock(name);
	for (const me of Object.values(Game.Upgrades)) if (me.unlocked && ['', 'cookie'].includes(me.pool) && luck() < share) me.bought = 1;
	Game.cookies = 0;
	Game.CalculateGains();
	Game.RebuildUpgrades();
}; window.realNotify = window.realNotify || Game.Notify; Game.Notify = () => {}; 1"""

# Carries out every package for real, step by step in the store, and lets the game count.
PACKAGES = """(rate => {
	const total = () => { Game.CalculateGains(); return Game.cookiesPs + rate * Game.mouseCps(); };
	const wrong = [], kinds = [], fields = ['amount', 'bought', 'highest', 'unlocked', 'won'];
	total();
	for (const offer of CookieClickerAutomation.advice().filter(offer => offer.opens.length)) {
		const things = [...Game.ObjectsById, ...Object.values(Game.Upgrades), ...Object.values(Game.Achievements)];
		const before = things.map(thing => fields.map(field => thing[field])), won = Game.AchievementsOwned, now = total();
		const me = Game.Objects[offer.name], opened = offer.opens.map(name => Object.values(Game.Upgrades).find(up => up.dname === name));
		const price = me.getPrice(), closed = opened.every(up => !up.unlocked);
		Game.cookies = 1e60;
		let spent = 0;
		const spend = Game.Spend;
		Game.Spend = cookies => { spent += cookies; };
		while (!opened.every(up => up.unlocked) && me.amount < 1000) me.buy(1);
		for (const up of opened) up.buy(1);
		Game.Spend = spend;
		const gain = total() - now, off = (a, b, most) => Math.abs(a - b) > b * 1e-6 + most;
		// The totals of a rich bakery round a little, and the store rounds the price of every building up.
		if (!closed || offer.price !== price || off(offer.gain, gain, now * 1e-12) || off(offer.payback * offer.gain, spent, 60)) wrong.push([offer, gain, spent]);
		kinds.push(...opened.map(up => me.id === 0 ? 'cursor' : up.buildingTie2 ? 'synergy' : me.grandma === up ? 'grandma' : 'tier'), Game.AchievementsOwned > won ? 'milk' : '');
		things.forEach((thing, i) => fields.forEach((field, k) => { if (before[i][k] !== undefined) thing[field] = before[i][k]; }));
		Game.AchievementsOwned = won;
		Game.cookies = 0;
		total();
	}
	return [wrong, kinds];
})"""


# Upgrades that lean on two buildings are so dear that their packages hardly ever win. At another price they do.
CHEAP = """window.usual = Object.values(Game.Upgrades).filter(me => me.buildingTie2 || Game.GrandmaSynergies.includes(me.name)).map(me => [me, me.priceFunc]);
	for (const [me] of usual) me.priceFunc = () => 1000; 1"""


def test_packages_are_what_they_say(page):
    """Enough of a building to open its next upgrade, that upgrade, and the milk of the achievements on the way."""
    page.js(f"{ME}.pause(); 1")
    page.set(rate=20)
    page.js(BAKERY)
    page.js(CHEAP)
    try:
        seen = []
        for amounts in ([23, 40, 30, 20, 10], [97, 98, 13, 47, 24, 24, 23, 22, 21, 14, 12, 11], [23, 20] + 9 * [14] + 9 * [16], [60, 60] + 9 * [74] + 9 * [80],
                        [147, 199, 148, 149, 146, 148, 97, 98, 99, 96, 95, 99, 74, 73, 72, 71, 49, 48, 13, 12]):
            page.js(f"bakery({amounts}, 1, 0, 1, ['Synergies Vol. I', 'Synergies Vol. II']); 1")
            wrong, kinds = page.js(f"{PACKAGES}(20)")
            assert wrong == []
            seen += kinds
        print({kind: seen.count(kind) for kind in set(seen)})
        assert {"cursor", "tier", "synergy", "grandma", "milk"} <= set(seen) and len(seen) > 40
    finally:
        page.js("for (const [me, rule] of usual) me.priceFunc = rule; Game.Notify = realNotify; 1")


def test_milk_counts_only_for_achievements_still_to_win(page):
    page.js(f"{ME}.pause(); 1")
    page.set(big_cookie=False, buy_upgrades=False)
    page.js(BAKERY)
    worth = f"{ME}.advice().find(offer => offer.name === 'Grandma').gain"
    try:
        # One more grandma makes it 50, which wins "Sloppy kisses". Kitten helpers and workers turn that into cookies.
        first, again, income = page.js(f"""bakery([30, 49, 10], 1, 0, 1); Game.AchievementsOwned = 50; Game.CalculateGains(); window.first = {worth};
            Game.Achievements['Sloppy kisses'].won = 1; [first, {worth}, Game.cookiesPs]""")
        assert first - again == pytest.approx(income * 0.04 * (0.1 / 1.2 + 0.125 / 1.25), rel=0.05)
    finally:
        page.js("Game.Notify = realNotify; 1")


def test_small_effects_are_not_guesses(page):
    """In a rich bakery they would drown in the rounding, and count as something no formula knows."""
    page.js(f"{ME}.pause(); 1")
    page.set(big_cookie=False)
    page.js(BAKERY)
    try:
        offers, times, income = page.js(f"""bakery([20, ...Array(19).fill(300)], 1, 0, 1); Game.Unlock('Million fingers');
            for (const name of ['Reinforced index finger', 'Million fingers', 'Thousand fingers']) Game.Upgrades[name].bought = 0;
            Game.CalculateGains(); Game.RebuildUpgrades(); [{ME}.advice(), Game.globalCpsMult, Game.cookiesPs]""")
        offers = {offer["name"]: offer for offer in offers}
        finger = offers["Reinforced index finger"]
        # Twenty cursors at 0.1, doubled twice by the other two upgrades like it, and now once more.
        assert income > 1e16 and finger["gain"] == pytest.approx(20 * 0.1 * 4 * times, rel=1e-9) and not finger["guess"]
        assert "Million fingers" not in offers  # nothing to multiply yet
    finally:
        page.js("Game.Notify = realNotify; 1")


@pytest.mark.parametrize("effect", ["'frenzy', 60, 7", "'clot', 60, 0.5", "'cursed finger', 60, 1000"])
def test_effects_do_not_sway_the_advice(page, effect):
    page.js(f"{ME}.pause(); 1")
    page.own(Cursor=30, Grandma=30, Farm=20, Mine=10)
    advice = f"Game.CalculateGains(); {ME}.advice().map(offer => [offer.name, offer.payback])"
    plain, during = page.js(advice), page.js(f"Game.gainBuff({effect}); {advice}")
    assert page.js("Game.cookiesPs !== Game.unbuffedCps") and len(plain) > 10
    assert [name for name, _ in during] == [name for name, _ in plain]
    assert [payback for _, payback in during] == pytest.approx([payback for _, payback in plain])


def test_golden_cookies_shorten_the_payback(page):
    """And upgrades that make them better are worth what they add to that."""
    page.js(f"{ME}.pause(); 1")
    page.set(big_cookie=False)
    page.js("""window.worthOf = (name, change) => {  // in one go, so the game can't count in between
		change();
		Game.RebuildUpgrades();
		Game.CalculateGains();
		return CookieClickerAutomation.advice().find(offer => offer.name === name);
	}; 1""")
    farm = "worthOf('Farm', () => { %s; })"
    everything = "for (const me of Object.values(Game.Objects)) { me.amount = me.bought = 100; me.free = 0; } for (const it of Game.CpsAchievements) it.won = 1"
    plain, income = page.js(f"[{farm % everything}.payback, Game.cookiesPs]")
    assert plain / page.js(farm % "Game.goldenClicks = 80")["payback"] == pytest.approx(2, rel=0.01)
    for name, worth, times in (("Lucky day", 0.75, 3.5), ("Serendipity", 6 / 7, 6.5), ("Get lucky", 25 / 6.5 - 1, 25)):
        better = page.js(f"worthOf('{name}', () => Game.Unlock('{name}'))")
        assert better["guess"] and better["gain"] == pytest.approx(worth * income, rel=0.01)
        assert plain / page.js(farm % f"Game.Upgrades['{name}'].bought = 1")["payback"] == pytest.approx(times, rel=0.01)
    # Nobody clicks golden cookies while they are switched off, or while Holobore would leave because of one.
    switched = page.js(farm % "Game.Upgrades['Golden switch [off]'].bought = 1")["payback"]
    page.js("Game.Upgrades['Golden switch [off]'].bought = 0; 1")
    holobore = page.js(farm % "window.gods = Game.hasGod; Game.hasGod = god => god === 'asceticism'")["payback"]
    page.js("Game.hasGod = gods; 1")
    assert [switched * 1.5, holobore * 1.15] == pytest.approx([plain, plain], rel=0.01)  # both bake more by themselves


# Buys the best offer with cookies that come from nowhere, and lets the game notice what that opens.
RUN = """window.look = () => { Game.CalculateGains(); Game.RebuildUpgrades(); return [Game.WriteSave(1), CookieClickerAutomation.advice()[0], Game.unbuffedCps, Game.AchievementsOwned]; };
window.take = (offer, golden) => {
	Game.cookies = offer.price;
	Game.cookiesEarned += offer.price;
	(offer.kind === 'building' ? Game.Objects : Game.Upgrades)[offer.name].buy(1);
	Game.goldenClicks = golden;
	for (const [name, clicks] of [['Lucky day', 7], ['Serendipity', 27], ['Get lucky', 77]]) if (golden >= clicks) Game.Unlock(name);
	for (let i = 0; i < 151; i++) Game.Logic();
	return look();
}; 1"""


def test_chooses_like_the_python_version(page):
    """The first 450 purchases of a run, one by one. After ascending they differ, because only the page knows which achievements are won."""
    page.js(f"{ME}.pause(); 1")
    page.js(RUN)
    (save, best, cps, won), packages = page.js("look()"), 0
    for n in range(450):
        state = replace(parse(save), cps=cps, cps_is_estimate=not cps, achievements=won)
        theirs = choose(state, 10, allow=lambda purchase: purchase.section != "research")
        assert (best["name"], best["price"], bool(best["opens"])) == (theirs.name, theirs.price, "open" in theirs.reason), (n, best, theirs)
        assert best["payback"] == pytest.approx(theirs.payback, rel=1e-6), (n, best, theirs)
        packages += bool(best["opens"])
        save, best, cps, won = page.js(f"take({json.dumps(best)}, {n // 3})")
    print(f"{packages} of 450 were packages")
    assert packages > 25


def test_advice_leaves_no_mark(page):
    """Game.CalculateGains gives achievements for cookies per second, so the advice must not lean on it."""
    page.js(f"{ME}.pause(); 1")
    page.own(Farm=30)
    result = page.js("""(() => {
		Game.CalculateGains();
		const calls = [], real = {};
		for (const name of ['Win', 'CalculateGains', 'Unlock', 'Earn', 'Spend', 'Lock', 'Notify', 'RebuildUpgrades', 'RefreshStore']) {
			real[name] = Game[name];
			Game[name] = (...given) => { calls.push(name); return real[name](...given); };
		}
		const plain = thing => JSON.stringify(Object.entries(thing).filter(([, v]) => typeof v !== 'object' && typeof v !== 'function'));
		const picture = () => [plain(Game), JSON.stringify([Game.cookiesPsByType, Game.cookiesMultByType, Game.effs]),
			...Object.values(Game.Objects).map(plain), ...Object.values(Game.Upgrades).map(plain), ...Object.values(Game.Achievements).map(plain)].join();
		const before = picture();
		let offers;
		for (let i = 0; i < 200; i++) offers = CookieClickerAutomation.advice();
		const same = before === picture();
		Object.assign(Game, real);
		return [calls, same, offers.length];
	})()""")
    assert result[:2] == [[], True] and result[2] >= 20


# What the fair tier never does

FORBIDDEN = ["LoadSave", "ImportSaveCode", "HardReset", "Reset", "Ascend", "Reincarnate", "spendLump", "UpgradeDragon", "SelectDragonAura", "gainLumps",
             "gainBuff", "Earn", "shimmer", "CalculateGains", "WriteSave", "Loop", "CollectWrinklers", "Win", "Unlock", "registerMod"]


def test_leaves_your_decisions_to_you(page):
    page.js("""
		const direct = () => (new Error().stack.split('\\n')[3] || '').includes('companion.js');
		window.crossed = [];
		window.realOnes = {};
		for (const name of NAMES) {
			const real = realOnes[name] = Game[name];
			if (typeof real !== 'function' || name === 'Loop') continue;
			Game[name] = function (...given) { if (direct()) crossed.push(name); return new.target ? new real(...given) : real.apply(this, given); };
			Game[name].prototype = real.prototype;
		}
		for (const me of Object.values(Game.Objects)) me.getFree(20);
		for (const me of Object.values(Game.Upgrades)) if (['', 'tech', 'toggle', 'cookie'].includes(me.pool)) me.unlocked = 1;
		Game.season = Game.baseSeason = 'christmas'; Game.lumps = Game.lumpsTotal = 50; Game.cookies = Game.cookiesEarned = 1e60; Game.recalculateGains = 1; Game.upgradesToRebuild = 1; 1
	""".replace("NAMES", json.dumps(FORBIDDEN)))
    page.set(rate=45, presents=False)
    time.sleep(12)
    state = page.js("""(() => {
		const bad = Object.values(Game.Upgrades).filter(me => me.bought && !['', 'cookie'].includes(me.pool)).map(me => me.name);
		for (const name of ['Bingo center/Research facility', 'A crumbly egg', 'Chocolate egg', 'Sacrificial rolling pins', 'Sugar frenzy']) if (Game.Has(name)) bad.push(name);
		return { bad, crossed, season: Game.season, lumps: Game.lumps, dragon: Game.dragonLevel, resets: Game.resets, wrath: Game.elderWrath, pledges: Game.pledges,
			levels: Object.values(Game.Objects).some(me => me.level), ascending: Game.OnAscend, bought: CookieClickerAutomation.status().counts.bought };
	})()""")
    page.js("for (const name in realOnes) Game[name] = realOnes[name]; 1")
    assert state.pop("bought") > 20
    assert state == {"bad": [], "crossed": [], "season": "christmas", "lumps": 50, "dragon": 0, "resets": 0, "wrath": 0, "pledges": 0,
                     "levels": False, "ascending": 0}


def test_rests_while_ascending(page):
    page.js("Game.cookies = 1e4; Game.OnAscend = 1; 1")
    try:
        time.sleep(0.5)
        before = page.js("[Game.cookieClicks, Game.BuildingsOwned]")
        time.sleep(1.5)
        assert page.js("[Game.cookieClicks, Game.BuildingsOwned]") == before and page.status["state"] == "ascending"
        assert "Ascending" in page.words()
    finally:
        page.js("Game.OnAscend = 0; 1")
    until(lambda: page.js("Game.cookieClicks") > before[0])


def test_one_broken_part_stops_nothing_else(shared):
    shared.fresh()
    shared.js("window.stock = Game.UpgradesInStore; Object.defineProperty(Game, 'UpgradesInStore', { configurable: true, get() { throw new Error('gone'); } }); 1")
    try:
        until(lambda: any("Stopped buying" in text for text in shared.log), 15)
        clicks = shared.js("Game.cookieClicks")
        shared.js("new Game.shimmer('reindeer'); 1")
        until(lambda: shared.js("Game.shimmers.length") == 0)
        assert shared.js("Game.cookieClicks") > clicks
        assert len(shared.problems) <= 2  # not every second
    finally:
        shared.js("delete Game.UpgradesInStore; Game.UpgradesInStore = window.stock; Game.upgradesToRebuild = 1; 1")


# Time


def pace_of(page, seconds):
    """Game seconds, clicks and real seconds that went by."""
    now = "[Game.T / Game.fps, Game.cookieClicks, Date.now() / 1000]"
    start = page.js(now)
    time.sleep(seconds)
    return [b - a for a, b in zip(start, page.js(now))]


def test_keeps_playing_in_a_minimized_window(page):
    page.set(rate=20, buying="off")
    page.minimize()
    try:
        time.sleep(2)
        page.js("new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); 1")
        game, clicks, real = pace_of(page, 8)
        assert real - 1.8 < game < real + 1.8  # it catches up in steps of a second and a half
        assert clicks == pytest.approx(20 * real, rel=0.06, abs=4)
        assert page.status["worker"] and page.js("Game.shimmers.length") == 0
    finally:
        page.minimize(False)


def test_covers_a_loop_that_runs_once_in_a_long_while(page):
    """Chrome slows a hidden game to one round a minute. Here it is one every six seconds."""
    with stopped_loop(page):
        page.js("Game.season = 'christmas'; new Game.shimmer('reindeer'); 1")
        until(lambda: page.status["counts"].get("reindeer"), 6)
        time.sleep(2)
        total = 0
        for _ in range(3):
            game, clicks, real = pace_of(page, 6)
            assert clicks == pytest.approx(10 * real, rel=0.1, abs=4)
            total += game - real
            page.js("{ const set = window.setTimeout; window.setTimeout = () => 0; window.realLoop(); window.setTimeout = set; } 1")
        assert -4 < total < 0.3  # never ahead of the clock, and no more behind than one catch-up


@pytest.mark.parametrize("blocked", ["throw new Error('blocked')",
                                     "setTimeout(() => this.onerror({ preventDefault() {} }), 50); this.postMessage = this.terminate = () => {}",
                                     "this.postMessage = this.terminate = () => {}"], ids=["refused", "fails later", "stays silent"])
def test_gets_by_without_a_worker(page, blocked):
    page.stop()
    page.js(f"window.RealWorker = window.Worker; window.Worker = function () {{ {blocked}; }}; 1")
    try:
        page.start(rate=10)
        until(lambda: page.js("Game.cookieClicks") > 20, 12)
        assert not page.status["worker"]
    finally:
        page.js("window.Worker = window.RealWorker; 1")


def test_never_helps_a_game_that_keeps_time_by_itself(page):
    """Should a new version count hidden time in its own way, both together would run too fast."""
    with stopped_loop(page):
        start, frames = page.js("""(() => {
			let last = Date.now(), due = 0;
			window.own = setInterval(() => { const now = Date.now(); due += now - last; last = now; while (due > 1000 / Game.fps) { Game.Logic(); due -= 1000 / Game.fps; } }, 30);
			return [Date.now(), Game.T];
		})()""")
        try:
            until(lambda: any("keep time" in text for text in page.log), 25)
            time.sleep(4)
            now, after = page.js("[Date.now(), Game.T]")
            assert (after - frames) / 30 - (now - start) / 1000 < 9
        finally:
            page.js("clearInterval(window.own); 1")


def test_holds_a_lock_only_while_it_plays(page):
    """Chrome may freeze a busy hidden tab, but not one that holds a lock."""
    page.stop()
    page.js("""window.held = 0; Object.defineProperty(navigator, 'locks', { configurable: true, value: {
		request: async (name, how, work) => { held++; await work(); held--; } } }); 1""")
    try:
        page.start()
        until(lambda: page.js("held") == 1)
        page.js(f"{ME}.pause(); 1")
        until(lambda: page.js("held") == 0)
        page.js(f"{ME}.start(); 1")
        until(lambda: page.js("held") == 1)
        page.js(f"{ME}.stop(); 1")
        until(lambda: page.js("held") == 0)
    finally:
        page.js("delete navigator.locks; 1")
        page.start()


def test_spares_the_game_from_drawing_when_no_frames_come(page):
    """Some Linux desktops do this to windows on another workspace, without calling them hidden."""
    page.js("window.realFrames = window.requestAnimationFrame; window.waitingFrames = []; window.requestAnimationFrame = act => { waitingFrames.push(act); return 1; }; 1")
    try:
        until(lambda: page.js("Game.visible") is False)
        clicks = page.js("Game.cookieClicks")
        time.sleep(1)
        assert page.js("Game.cookieClicks") > clicks
        page.js("window.requestAnimationFrame = realFrames; waitingFrames.splice(0).forEach(act => act()); 1")
        assert page.js("Game.visible") is True
    finally:
        page.js("window.requestAnimationFrame = realFrames; Game.visible = true; 1")


def test_uses_little_of_the_processor(page):
    page.own(**dict.fromkeys(["Cursor", "Grandma", "Farm", "Mine", "Factory", "Bank", "Temple"], 40))
    page.call("Profiler.enable")
    page.call("Profiler.setSamplingInterval", interval=500)
    for rate, most in ((10, 0.05), (45, 0.10)):
        page.set(rate=rate)
        page.call("Profiler.start")
        time.sleep(4)
        profile = page.call("Profiler.stop")["profile"]
        mine = {node["id"] for node in profile["nodes"] if node["callFrame"]["url"] == "companion.js"}
        used = sum(took for node, took in zip(profile["samples"], profile["timeDeltas"]) if node in mine)
        share = used / (profile["endTime"] - profile["startTime"])
        print(f"{rate} clicks a second: {share:.2%} of one core")
        assert share < most


# Alerts

CALLS = """window.calls = []; window.asked = 0; window.RealNotification = window.Notification;
	window.Notification = class { constructor(text, how) { calls.push(text); this.how = how; } close() { calls.push('closed'); }
		static requestPermission() { asked++; this.permission = 'ANSWER'; return Promise.resolve('ANSWER'); } };
	Notification.permission = 'default'; 1"""


@pytest.fixture
def calls(page):
    page.js(CALLS.replace("ANSWER", "granted"))
    yield page
    page.js("window.Notification = window.RealNotification; 1")


def test_calls_for_golden_cookies_that_it_does_not_catch(calls):
    calls.set(golden=False)
    assert calls.js("asked") == 0
    calls.press("Settings")
    calls.press("Tell me about golden cookies")
    assert calls.js("asked") == 1
    calls.js("new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); 1")
    until(lambda: calls.js("calls.length"))
    time.sleep(1)
    assert calls.js("calls") == ["A golden cookie is waiting"]
    calls.js("Game.killShimmers(); 1")
    until(lambda: calls.js("calls.length") == 2)
    calls.js("new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); 1")
    until(lambda: calls.js("calls.length") == 3)
    calls.set(golden=True)
    calls.js("Game.killShimmers(); 1")
    until(lambda: calls.js("calls.length") == 4)
    calls.js("new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); 1")
    time.sleep(1)
    assert calls.js("calls.length") == 4  # it caught that one
    calls.set(golden_first=True)
    calls.js("new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); 1")
    until(lambda: calls.js("calls.length") == 5)  # and leaves this one to the player


def test_calls_once_for_a_big_combo(calls):
    calls.set(alert_combo=True)
    calls.js("Game.gainBuff('frenzy', 60, 7); 1")
    time.sleep(0.7)
    assert calls.js("calls") == []
    calls.js("Game.gainBuff('click frenzy', 60, 777); 1")
    until(lambda: any("×5,439" in text for text in calls.log))
    time.sleep(0.7)
    assert len([text for text in calls.log if "combo" in text]) == 1
    calls.js("Game.killBuffs(); 1")


@pytest.mark.parametrize("how", ["denied", "missing"])
def test_uses_the_title_when_notifications_are_not_possible(page, how):
    page.js(CALLS.replace("ANSWER", "denied") if how == "denied" else "window.RealNotification = window.Notification; window.Notification = undefined; 1")
    try:
        page.set(golden=False, alert_golden=True)
        page.js("new Game.shimmer('golden', {noWrath: true, type: 'multiply cookies'}); 1")
        until(lambda: "golden cookie is waiting" in page.js("document.title"))
        time.sleep(2.5)  # the game writes its own title every two seconds
        assert page.js("document.title").count("waiting") == 1
        page.js("Game.killShimmers(); 1")
        until(lambda: "waiting" not in page.js("document.title"))
    finally:
        page.js("window.Notification = window.RealNotification; 1")


# Settings


def test_settings_outlive_a_reload(shared):
    shared.fresh()
    shared.set(rate=17, hud_theme="honey", wrath=True, buying="ask", keys={"hide": "Shift+KeyJ"})
    shared.reload()
    shared.calm()
    shared.js(shared.script + "\n;1")
    kept = shared.status["settings"]
    assert (kept["rate"], kept["hud_theme"], kept["wrath"], kept["buying"], kept["keys"]["hide"]) == (17, "honey", True, "ask", "Shift+KeyJ")
    assert [key for key in shared.js("Object.keys(localStorage)") if not key.startswith("CookieClicker")] == [STORE]


ODD = {"rate": "fast", "hud_scale": 99, "buying": "steal", "blatant": True, "extras": [1], "keys": {"panic": "<b>"}, "pins": "x", "nonsense": 1,
       "__proto__": {"rate": 3}}


@pytest.mark.parametrize("junk", ["{", "null", "[]", '{"settings": 5}', json.dumps({"settings": ODD, "dismissed": 3})])
def test_ignores_settings_that_make_no_sense(page, junk):
    page.stop()
    page.js(f"localStorage.setItem('{STORE}', {json.dumps(junk)}); 1")
    page.start()
    kept = page.status["settings"]
    assert (kept["rate"], kept["buying"], kept["keys"]["panic"], kept["pins"]) == (10, "auto", "Shift+KeyX", [])
    assert kept["hud_scale"] <= 1.6 and not {"nonsense", "blatant"} & set(kept) and page.status["suite"]["blatant"] is False


def test_reset_brings_everything_back_except_the_place(page):
    page.set(rate=40, hud_x=50, hud_y=60, hud_theme="frost", keys={"hide": ""})
    page.press("Settings")
    page.press("Reset all")
    page.press("Reset")
    kept = page.status["settings"]
    assert (kept["rate"], kept["hud_theme"], kept["hud_x"], kept["keys"]["hide"]) == (10, "smoke", 50, "Shift+KeyH")


def test_settings_travel_as_text(page):
    page.set(rate=31, hud_theme="clear")
    page.press("Settings")
    page.press("Copy or paste")
    text = json.loads(page.js(f"{page.find('textarea')}.value"))
    assert text["rate"] == 31 and "hud_x" not in text
    page.js(f"{page.find('textarea')}.value = 'hello'; 1")
    page.press("Use")
    assert "isn’t a text from here" in page.words(".sheet")
    page.js(f"{page.find('textarea')}.value = '{json.dumps({'rate': 12, 'hud_theme': 'frost'})}'; 1")
    page.press("Use")
    assert page.js(f"{page.find('.sheet')}") is None
    assert (page.status["settings"]["rate"], page.status["settings"]["hud_theme"]) == (12, "frost")


def test_reminders_stay_away_once_dismissed(page):
    page.set(buying="off")
    page.js("Game.lumps = Game.lumpsTotal = 1; 1")
    assert page.status["reminder"]["id"] == "lumps-first"
    until(lambda: "sugar lump" in page.words())
    page.press("Dismiss")
    assert page.status["reminder"]["id"] == "welcome"
    until(lambda: "Drag this panel anywhere, Shift+H hides it" in page.words())
    page.press("Dismiss")
    page.start()
    assert page.status["reminder"] is None


def test_counts_the_session(page):
    page.set(buying="off", big_cookie=False)
    page.own(Farm=100)
    time.sleep(5)
    session, cps = page.status["session"], page.js("Game.cookiesPs")
    assert session["perHour"] == pytest.approx(cps * 3600, rel=0.3) and session["seconds"] > 3
    page.js("Game.cookiesEarned = 0; 1")  # a new run
    time.sleep(1.5)
    assert session["earned"] <= page.status["session"]["earned"] < 1e6
    page.js("Game.cookiesEarned = Game.cookies = 1e15; window.rich = Game.WriteSave(1); Game.cookiesEarned = Game.cookies = 0; Game.LoadSave(rich); 1")
    time.sleep(2.5)
    assert page.js("Game.cookiesEarned") >= 1e15 and page.status["session"]["earned"] < 1e6


# The panel


def test_the_panel_keeps_clicks_and_typing_to_itself(suite):
    suite.js("""window.heard = []; for (const kind of ['mousedown', 'click', 'keydown', 'keyup', 'wheel', 'mousewheel']) document.addEventListener(kind, e => heard.push(kind + ' ' + (e.key || ''))); 1""")
    clicks = suite.js("Game.TickerClicks")
    suite.press("Suite")
    suite.click(*suite.middle(".find input"))
    for letter in "gold":
        suite.key("Key" + letter.upper(), letter, text=letter)
    suite.key("Enter")
    suite.mouse("mouseWheel", *suite.middle(".scroll"), deltaX=0, deltaY=40)
    time.sleep(0.2)
    assert suite.js(f"{suite.find('.find input')}.value") == "gold"
    assert suite.js("heard") == [] and suite.js("[Game.TickerClicks, Game.mouseDown, Game.keys.filter(Boolean).length]") == [clicks, 0, 0]
    suite.key("KeyS", "s", ctrl=True)  # saves the game, so it may pass
    assert "keydown s" in suite.js("heard")


def test_a_key_held_down_in_the_game_is_let_go_in_the_panel(suite):
    """Otherwise the store would go on buying a hundred at a time."""
    suite.call("Input.dispatchKeyEvent", type="keyDown", code="ShiftLeft", key="Shift", windowsVirtualKeyCode=16, modifiers=8)
    assert suite.js("Game.keys[16]") == 1
    suite.js(f"{suite.find('.dial')}.focus(); 1")
    suite.call("Input.dispatchKeyEvent", type="keyUp", code="ShiftLeft", key="Shift", windowsVirtualKeyCode=16)
    assert suite.js("Game.keys[16]") == 0


def test_the_dial_turns_and_presses(page):
    x, y = page.middle(".dial")
    page.click(x, y)
    assert page.status["running"] is False
    page.click(x, y)
    assert page.status["running"] is True
    page.drag((x, y + 50), (x + 60, y))
    assert page.status["settings"]["rate"] == pytest.approx(37, abs=2) and page.status["running"] is True
    page.js(f"{page.find('.dial')}.focus(); 1")
    page.key("ArrowUp")
    page.key("Home")
    assert page.status["settings"]["rate"] == 1
    page.key("Space", " ")
    assert page.status["running"] is False


def test_moves_by_hand_and_by_keyboard_and_stays_on_screen(page):
    left, top, right, _ = page.place()
    page.drag((left + 80, top + 6), (120, 60))
    moved = page.place()
    assert moved[:2] == pytest.approx([40, 54], abs=3)
    page.start()
    assert page.place()[:2] == moved[:2]  # it remembers
    page.js(f"{page.find('.grip')}.focus(); 1")
    page.key("ArrowRight")
    assert page.place()[0] == moved[0] + 16
    page.drag((page.place()[0] + 80, page.place()[1] + 6), (3000, 3000))
    try:
        for width, height in ((900, 500), (320, 480), (1280, 900)):
            page.size(width, height)
            for scale in (0.8, 1.6):
                page.set(hud_scale=scale)
                time.sleep(0.2)
                left, top, right, bottom = page.place()
                assert left >= 0 and top >= 0 and right <= width and bottom <= height
    finally:
        page.call("Emulation.clearDeviceMetricsOverride")


def test_shortcuts(page):
    page.key("KeyH", "H", shift=True)
    assert page.js("getComputedStyle(document.querySelector('cookie-clicker-automation')).display") == "none"
    page.key("KeyH", "H", shift=True)
    assert page.js("getComputedStyle(document.querySelector('cookie-clicker-automation')).display") != "none"
    page.key("KeyP", "P", shift=True)
    assert page.status["running"] is False
    page.js("Game.Prompt('<input id=naming>', ['Yes']); l('naming').focus(); 1")
    page.key("KeyP", "P", shift=True)  # typing a name
    assert page.status["running"] is False
    page.js("Game.ClosePrompt(); document.activeElement.blur(); 1")


def test_says_how_to_bring_the_panel_back(page):
    page.js("window.said = []; window.realNotify = Game.Notify; Game.Notify = (title, text) => said.push(text); 1")
    page.key("KeyH", "H", shift=True)
    page.js("Game.Notify = realNotify; 1")
    assert page.js("said") == ["The panel is hidden. Shift+H brings it back."]
    page.key("KeyH", "H", shift=True)


def test_says_how_to_wake_a_sleeping_game(page):
    page.js("Game.timedout = true; 1")
    until(lambda: "Press “Click here” in it to wake it up." in page.words())
    assert "Reload" not in page.words()
    page.js("Game.timedout = false; 1")


def test_shortcuts_can_be_changed_and_removed(page):
    page.press("Settings")
    page.press("Keys")
    page.press("Start or pause: Shift+P. Change it")
    page.key("KeyS", "s", ctrl=True)
    assert "Pick something else" in page.words()
    page.key("KeyJ", "j")
    assert page.status["settings"]["keys"]["toggle"] == "KeyJ|J" and page.status["running"] is True
    page.key("KeyJ", "j")
    assert page.status["running"] is False
    page.press("Show or hide this panel: Shift+H. Change it")
    page.key("KeyJ", "j")
    assert (page.status["settings"]["keys"]["hide"], page.status["settings"]["keys"]["toggle"]) == ("KeyJ|J", "")
    page.press("Remove the shortcut for show or hide this panel")
    page.key("KeyJ", "j")
    assert page.js("getComputedStyle(document.querySelector('cookie-clicker-automation')).display") != "none"


def test_one_key_and_one_button_stop_everything(suite):
    for stop in (lambda: suite.key("KeyX", "X", shift=True), lambda: suite.press("Stop everything")):
        suite.js(f"{ME}.start(); {ME}.blatant(true); 1")
        assert suite.status["suite"]["blatant"] and suite.status["running"]
        stop()
        assert not suite.status["suite"]["blatant"] and not suite.status["running"] and not suite.status["suite"]["sandbox"]


def test_pages_keep_their_place(page):
    page.press("Settings")
    page.js(f"{page.find('.scroll')}.scrollTop = 150; 1")
    page.set(rate=22, buy_upgrades=False)
    time.sleep(1.2)
    assert page.js(f"{page.find('.scroll')}.scrollTop") == 150
    page.press("Session")
    page.press("Settings")
    assert page.js(f"{page.find('.scroll')}.scrollTop") == 150


def test_the_log_can_be_sorted(page):
    page.js("new Game.shimmer('reindeer'); Game.cookies = 200; 1")
    until(lambda: "Caught a reindeer" in page.log and any("Bought" in text for text in page.log))
    page.press("Session")

    def lines():
        return page.js(f"[...{page.find('.page:not([hidden]) .news')}.children].map(li => li.firstChild.textContent)")

    assert len(lines()) >= 3
    page.press("Caught")
    assert lines() == ["Caught a reindeer"]
    page.press("Bought")
    assert lines() and all(text.startswith("Bought") for text in lines())


def test_says_what_everything_is(suite):
    """Every control has a name for screen readers, on every page."""
    suite.call("Accessibility.enable")
    seen = set()
    for name in ("Play", "Suite", "Insight", "Session", "Settings"):
        suite.press(name)
        time.sleep(0.2)
        nodes = {node["nodeId"]: node for node in suite.call("Accessibility.getFullAXTree")["nodes"]}
        panel = next(node for node in nodes.values() if node.get("name", {}).get("value") == "Cookie Clicker Automation")
        inside = [panel]
        for node in inside:
            inside += [nodes[child] for child in node.get("childIds", []) if child in nodes]
            role = node.get("role", {}).get("value")
            if role in ("button", "slider", "switch", "radio", "searchbox", "combobox", "progressbar"):
                assert node.get("name", {}).get("value"), (name, node)
                seen.add(role)
    assert {"button", "slider", "switch", "radio", "searchbox"} <= seen


def test_the_keyboard_reaches_everything(suite):
    suite.js(f"{suite.find('.dial')}.focus(); 1")
    reached = set()
    for _ in range(40):
        suite.key("Tab")
        found = suite.js("(() => { const el = document.querySelector('cookie-clicker-automation').shadowRoot.activeElement; return el && [el.getAttribute('aria-label') || el.textContent || el.type, getComputedStyle(el.type === 'radio' ? el.nextSibling : el).outlineStyle]; })()")
        if not found:
            break
        reached.add(found[0].strip())
        assert found[1] == "solid", found
    assert {"Golden cookies", "Suite", "Settings", "Stop everything", "Shrink"} <= reached


def test_nothing_jumps_when_the_panel_asks(page):
    """The question takes the place of the bar, so the tiles below don't move away from under the pointer."""
    page.set(buying="ask", reminders=False, big_cookie=False)
    page.js("Game.goldenClicks = 1; 1")
    page.own(Cursor=23, Grandma=40, Farm=30, Mine=20)
    heights = {}
    for name, act in (("saving", "Game.cookies = 0"), ("asking", "Game.cookies = 1e9"), ("off", f"{ME}.set('buying', 'off')")):
        page.js(f"{act}; 1")
        if name == "asking":
            page.question()
        time.sleep(0.5)
        heights[name] = page.js(f"{page.find('.next')}.getBoundingClientRect().height")
    assert max(heights.values()) - min(heights.values()) < 2, heights


def test_shrinks_and_grows(page):
    page.press("Shrink")
    _, top, _, bottom = page.place()
    assert bottom - top < 70 and "clicks a second" in page.words(".mini")
    page.press("Pause")
    until(lambda: "Paused" in page.words(".mini"))
    page.press("Open")
    assert page.place()[3] - page.place()[1] > 400


# Readable on any background

INK = """(() => {
	const root = document.querySelector('cookie-clicker-automation').shadowRoot, found = [];
	const area = root.querySelector('.scroll').getBoundingClientRect(), nav = root.querySelector('.nav');
	for (const el of root.querySelectorAll('.panel *')) {
		const words = [...el.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
		if (!words.length || !el.getClientRects().length || el.closest('.unseen, [disabled], .dim, option')) continue;
		const range = document.createRange();
		range.selectNodeContents(words[0]);
		const box = range.getBoundingClientRect(), look = getComputedStyle(el), size = parseFloat(look.fontSize);
		if (!nav.contains(el) && !el.closest('.banner, .mini') && (box.top < area.top + 14 || box.bottom > area.bottom - 16)) continue;
		if (box.width < 2) continue;
		found.push({ words: words[0].textContent.trim().slice(0, 30), colour: look.color.match(/[\\d.]+/g).slice(0, 3).map(Number),
			large: size >= 24 || (size >= 18.6 && look.fontWeight >= 700), box: [box.left, box.top, box.right, box.bottom].map(Math.round) });
	}
	return found;
})()"""


def luminance(colour):
    import numpy as np

    part = np.asarray(colour, float) / 255
    part = np.where(part <= 0.04045, part / 12.92, ((part + 0.055) / 1.055) ** 2.4)
    return part @ [0.2126, 0.7152, 0.0722]


def worst_contrast(page):
    """The lowest contrast of any words on the page now, counted against each pixel behind them."""
    words = page.js(INK)
    page.js("{ const style = document.createElement('style'); style.id = 'no-ink'; style.textContent = '* { color: transparent !important; }';"
            "document.querySelector('cookie-clicker-automation').shadowRoot.append(style); } 1")
    time.sleep(0.25)
    picture = page.picture()[:, :, ::-1]
    page.js(f"{page.find('#no-ink')}.remove(); 1")
    worst = []
    for word in words:
        left, top, right, bottom = word["box"]
        behind = luminance(picture[top:bottom, left:right].reshape(-1, 3))
        ink = luminance(word["colour"])
        ratio = min((max(ink, b) + 0.05) / (min(ink, b) + 0.05) for b in (behind.min(), behind.max()))
        worst.append((ratio * (1.5 if word["large"] else 1), word["words"]))
    assert len(worst) > 5
    return min(worst)


STRIPES = "repeating-linear-gradient(45deg, #fff 0 14px, #000 14px 28px)"


@pytest.fixture
def backdrop(shared_suite):
    """Something to put behind the panel, instead of the game or on top of it."""
    page = shared_suite
    page.js("window.vaultRefuses = window.vaultSticks = window.trouble = 0; 1")
    page.fresh(buying="ask", hud_flash=False)
    page.own(Cursor=40, Grandma=30, Farm=22, Mine=15, Factory=8)
    page.js("""Game.cookies = 1e6; Game.CloseNotes();
        document.body.insertAdjacentHTML('beforeend', '<div id=behind style="position:fixed;inset:0;z-index:90000000"></div>'); 1""")
    yield lambda colour: page.js(f"document.getElementById('behind').style.background = '{colour}'; 1")
    page.js(f"document.getElementById('behind').remove(); {ME}.blatant(false); 1")


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("lens", [True, False], ids=["bent", "plain blur"])
def test_words_stay_readable_on_any_background(shared_suite, backdrop, theme, lens):
    """At least 4.5 to 1 for normal words and 3 to 1 for large ones, whatever the tint."""
    page = shared_suite

    def check(tint, colour, pages):
        page.set(hud_theme=theme, hud_lens=lens, hud_tint=tint)
        backdrop(colour)
        time.sleep(0.4)
        for name in pages:
            page.press(name)
            time.sleep(0.15)
            ratio, words = worst_contrast(page)
            assert ratio >= 4.5, (theme, tint, colour, name, words, round(float(ratio), 2))

    pages = ("Play", "Suite", "Blatant", "Autopilot", "Insight", "Session")
    for colour in ("#fff", "#000", STRIPES, "none") if lens else ("#fff", "#000"):
        check(0.4, colour, pages)
    for colour in ("#fff", "#000"):
        check(0, colour, pages[:3])
    page.js(f"{ME}.blatant(true); 1")
    for colour in ("#fff", "#000"):
        check(0.4, colour, ("Play", "Suite"))


# The suite with stand-ins


def test_parts_get_every_value_from_the_start(suite):
    assert suite.js("autoValues") == {"auto_research": False, "auto_share": 20}
    assert suite.js("blatantLog") == [] and suite.js("typeof blatantValues") == "undefined"
    suite.set(extras={"auto_research": True, "auto_share": 45, "blatant_speed": 9, "auto_unknown": 1, "<b>": 1})
    assert suite.js("autoValues") == {"auto_research": True, "auto_share": 45}
    assert suite.js("blatantLog") == []
    suite.set(extras={"auto_share": 4000})
    assert suite.js("autoValues.auto_share") == 20  # nonsense counts as not chosen
    assert "blatant_smuggled" not in [item["id"] for item in suite.js(f"{ME}.catalogue()")]


def test_parts_get_their_time(suite):
    start = suite.js("[autoTicks, Date.now()]")
    time.sleep(3)
    end = suite.js("[autoTicks, Date.now()]")
    assert 5 <= (end[0] - start[0]) / (end[1] - start[1]) * 1000 <= 60
    assert suite.js("blatantTicks") == 0
    suite.js(f"{ME}.pause(); 1")
    before = suite.js("autoTicks")
    time.sleep(0.5)
    assert suite.js("autoTicks") == before and suite.js("autoLog[autoLog.length - 1]") == "stop"


def test_blatant_plays_on_a_copy(suite):
    suite.press("Suite")
    suite.press("Blatant")
    suite.press("Party")
    assert suite.js("blatantLog") == []
    suite.press("Blatant mode")
    assert suite.js("vaultLog") == ["hold true", "enter"]
    assert suite.js("blatantLog") == ["apply"] and suite.js("blatantValues") == {"blatant_rain": True, "blatant_speed": 5, "blatant_effect": "any"}
    assert "Blatant, on a copy of your game" in suite.words(".banner")
    until(lambda: suite.js("blatantTicks") > 20)
    suite.js("Game.cookies = 1e30; 1")
    suite.press("Back to my real game")
    assert suite.js("blatantLog.slice(-1)") == ["stop"] and suite.js("vaultLog.slice(-2)") == ["leave", "hold false"]
    assert suite.js("Game.cookies") < 1e6 and suite.status["suite"]["blatant"] is False
    ticks = suite.js("blatantTicks")
    time.sleep(0.5)
    assert suite.js("blatantTicks") == ticks


@pytest.mark.parametrize("real", [False, True])
def test_blatant_stays_off_when_the_save_is_not_safe(suite, real):
    suite.js("window.vaultRefuses = 1; 1")
    suite.set(blatant_real=real)
    suite.press("Suite")
    suite.press("Blatant")
    suite.press("Blatant mode")
    if real:
        suite.press("Play for real")
    assert suite.status["suite"]["blatant"] is False and suite.js("blatantLog") == []
    assert suite.js("vaultLog.slice(-1)") == ["hold false"] or real
    assert "Blatant stays off" in suite.words()


@pytest.mark.parametrize("reason,undo", [("Game.OnAscend = 1", "Game.OnAscend = 0"), ("Game.timedout = true", "Game.timedout = false"),
                                         ("window.vaultRefuses = 1", "window.vaultRefuses = 0")], ids=["ascending", "asleep", "no copy"])
def test_blatant_does_not_start_later_by_itself(suite, reason, undo):
    suite.press("Suite")
    suite.press("Blatant")
    suite.js(f"{reason}; 1")
    try:
        suite.press("Blatant mode")
        assert suite.status["suite"]["blatant"] is False
    finally:
        suite.js(f"{undo}; 1")
    time.sleep(1.5)
    assert suite.status["suite"]["blatant"] is False and suite.js("blatantLog") == []
    assert suite.js(f"{suite.find('.master .toggle')}.getAttribute('aria-checked')") == "false"


def test_nothing_planned_on_the_copy_happens_to_the_real_game(suite):
    suite.set(buying="ask", rate=45)
    suite.js(f"{ME}.blatant(true); Game.cookies = 1e30; 1")
    until(lambda: (suite.status["next"] or {}).get("ask"))
    # The purchase was asked for on the copy, and clicks are owed, when the real game comes back.
    real = suite.js(f"""(() => {{ const end = Date.now() + 1000; while (Date.now() < end) {{}}
        {ME}.blatant(false); const seen = [Game.cookies, Game.cookieClicks, {ME}.status().next];
        {suite.find('.next .strong')}.click(); return seen; }})()""")
    assert real[2] is None and suite.js("Game.BuildingsOwned + Game.UpgradesOwned") == 0
    time.sleep(0.1)
    assert suite.js("Game.cookieClicks") - real[1] < 12  # a second's worth would be 45
    assert suite.js("Game.cookies") < 1e6


def test_playing_for_real_asks_and_keeps_a_restore_point(suite):
    suite.press("Suite")
    suite.press("Blatant")
    suite.press("For real")
    suite.press("Blatant mode")
    assert suite.js("vaultLog") == [] and "Go blatant on your real game?" in suite.words(".sheet")
    assert suite.js(f"{suite.find('#ask-text')}.textContent") == "This changes your real game. A restore point is stored first."
    suite.press("Cancel")
    assert suite.status["suite"]["blatant"] is False
    suite.press("Blatant mode")
    suite.press("Play for real")
    status = suite.status["suite"]
    assert suite.js("vaultLog.slice(0, 2)") == ["keep", "hold true"] and status["blatant"] and status["real"] and not status["sandbox"]
    assert "on your real game" in suite.words(".banner")
    suite.press("Switch it off")
    undo = "Blatant mode is off. What it changed stays. To undo it, go back to “Before playing for real” under Restore points."
    assert suite.log[-1] == undo and undo in suite.words(".master")
    suite.press("Restore points")
    suite.press("Go back")
    suite.js(f"[...{suite.find('.sheet')}.querySelectorAll('button')].pop().click(); 1")
    suite.press("Back")
    assert "To undo it" not in suite.words(".master")


def test_leaves_blatant_when_the_copy_is_gone(suite):
    suite.js(f"{ME}.blatant(true); loseCopy(); 1")
    until(lambda: not suite.status["suite"]["blatant"])
    assert any("copy of your game is gone" in text for text in suite.log)


def test_says_so_when_the_real_game_cannot_come_back_yet(suite):
    suite.js(f"{ME}.blatant(true); window.vaultSticks = 1; {ME}.blatant(false); 1")
    assert "Still on the copy" in suite.words(".banner")
    suite.js("window.vaultSticks = 0; 1")
    suite.press("Try again")
    assert suite.status["suite"]["sandbox"] is False


def test_blatant_is_off_after_a_reload():
    page = Page(FAKES)
    try:
        page.start()
        page.js(f"{ME}.set({{ extras: {{ blatant_rain: true }} }}); {ME}.blatant(true); 1")
        assert page.status["suite"]["blatant"]
        page.reload()
        page.calm()
        page.js(page.script + "\n;1")
        assert page.status["suite"]["blatant"] is False and page.js("blatantLog") == []
        assert page.status["settings"]["extras"] == {"blatant_rain": True}
    finally:
        page.close()


def test_the_page_is_made_from_the_catalogue(suite):
    suite.press("Suite")
    suite.press("Blatant")
    suite.press("Free things")
    text = suite.words()
    assert "A gift" in text and "Blatant mode" in text
    suite.press("Blatant mode")
    time.sleep(0.3)
    assert "The garden is still locked." in suite.words()
    suite.press("Ripe garden")  # can't be pressed
    suite.press("A gift")
    suite.press("Everything")
    assert "Really everything?" in suite.words(".sheet")
    suite.press("Cancel")
    suite.press("Everything")
    suite.press("Do it")
    assert suite.js("blatantLog.filter(line => line.startsWith('act'))") == ["act blatant_gift", "act blatant_all"]
    assert "Did blatant_gift" in suite.log


def test_says_what_came_of_a_press(suite):
    """Next to the button, for a while. Purchases and catches go on all the time, so they are never the answer."""
    suite.js(f"{ME}.blatant(true); 1")
    suite.press("Suite")
    suite.press("Blatant")
    suite.press("Free things")
    time.sleep(0.4)
    suite.press("A gift")
    assert "Did blatant_gift" in suite.words(".scroll")
    time.sleep(1.5)
    assert "Did blatant_gift" in suite.words(".scroll")


def test_stores_a_game_worth_keeping_with_buying_off_too(suite):
    suite.stop()
    suite.js("Game.cookiesEarned = 2e6; 1")
    suite.start(buying="off")
    until(lambda: any("Before the first start" in text for text in suite.log))
    time.sleep(0.6)
    assert suite.js("vaultLog.filter(word => word === 'keep').length") == 1


@pytest.mark.parametrize("compact", [False, True])
def test_the_autopilot_gives_notice(suite, compact):
    """In full, on every page, with the button that stops it. Nothing else is said meanwhile."""
    notice = "Ascending in 2 minutes: this doubles your prestige, from 400 to 812. Press Stop to stay"
    suite.set(hud_compact=compact, big_cookie=False)
    suite.js("Game.cookiesEarned = 1e30; 1")
    until(lambda: suite.status["reminder"] and suite.status["reminder"]["id"].startswith("ascend"))
    suite.js(f"autoTell({{ type: 'note', kind: 'alert', text: {json.dumps(notice)} }}); 1")
    for page in ("",) if compact else ("Settings", "Play", "Suite"):
        if page:
            suite.press(page)
        assert notice in suite.words() and suite.status["reminder"] is None
    whole = suite.js(f"(() => {{ const el = [...{suite.find('.panel')}.querySelectorAll('b, div')].find(el => el.textContent === {json.dumps(notice)} && el.getClientRects().length); return el.scrollWidth <= el.clientWidth + 1; }})()")
    assert whole and notice in suite.log[-2:]  # the first restore point can be stored right after it
    if compact:
        assert suite.js(f"{suite.find('.mini')}.scrollHeight <= {suite.find('.panel')}.clientHeight")
    until(lambda: "Ascending in 2 minutes" in suite.js("document.title"))
    suite.press("Stop")
    assert suite.status["state"] == "paused"
    until(lambda: notice not in suite.words() and "Ascending in" not in suite.js("document.title"))


def test_gives_no_hints_about_what_the_autopilot_decides(suite):
    suite.js("const lab = Game.Upgrades['Bingo center/Research facility']; lab.unlocked = 1; lab.bought = 0; Game.cookies = lab.getPrice() * 2; 1")
    suite.set(buying="off")
    assert suite.status["reminder"]["id"] == "research"
    suite.set(extras={"auto_research": True})
    assert suite.status["reminder"]["id"] == "welcome"


def test_presets_that_decide_a_lot_ask_first(suite):
    suite.press("Suite")
    assert "I decide" not in suite.words()  # it would only do what "All off" does
    suite.press("Everything by itself")
    assert "It also ascends. Really?" in suite.words(".sheet")
    suite.press("Cancel")
    assert suite.status["settings"]["extras"] == {}
    suite.press("Everything by itself")
    suite.press("Switch it on")
    assert suite.js("autoValues") == {"auto_research": True, "auto_share": 50} and "It decides." in suite.words()
    suite.press("All off")
    assert suite.js("autoValues") == {"auto_research": False, "auto_share": 20}


def test_one_search_covers_the_whole_suite(suite):
    """Autopilot before cheats, and the restore points under any name a player would try."""
    suite.press("Suite")
    search = lambda words: suite.js(f"(() => {{ const f = {suite.find('.find input')}; f.value = {json.dumps(words)}; f.dispatchEvent(new Event('input')); }})(); 1")
    search("s")
    text = suite.words()
    assert text.index("Share") < text.index("Blatant") < text.index("Game speed") and "Everything by itself" not in text
    for words in ("undo", "Backup", "restore"):
        search(words)
        assert "Restore points" in suite.words() and "Nothing here" not in suite.words()
    search("teapot")
    assert "Nothing here matches “teapot”." in suite.words() and "Restore points" not in suite.words()
    search("")
    assert "Everything by itself" in suite.words() and "Game speed" not in suite.words()


@pytest.mark.parametrize("baked,points", [(2e6, 1), (5e5, 0)])
def test_stores_a_game_worth_keeping_before_the_first_purchase(suite, baked, points):
    suite.stop()
    suite.js(f"Game.cookies = 1000; Game.cookiesEarned = {baked}; window.bakedAt = []; window.realSpend = Game.Spend; Game.Spend = n => {{ bakedAt.push(vaultLog.length); realSpend(n); }}; 1")
    try:
        suite.start()
        until(lambda: suite.js("bakedAt.length"))
        assert suite.js("bakedAt[0]") >= points and suite.js("vaultLog.filter(word => word === 'keep').length") == points
        assert suite.status["suite"]["vault"] == [] if not points else suite.status["suite"]["vault"][0]["label"] == "Before the first start"
    finally:
        suite.js("Game.Spend = realSpend; 1")


def test_search_finds_things_in_folded_groups(suite):
    suite.press("Suite")
    suite.press("Blatant")
    find = ".page:not([hidden]) .find input"
    for word, there, gone in (("speed", "Game speed", "Golden rain"), ("golden", "Golden rain", "Game speed"), ("nothing like this", "Nothing here matches", "Golden rain")):
        suite.js(f"{{ const field = {suite.find(find)}; field.value = '{word}'; field.dispatchEvent(new Event('input')); }} 1")
        assert there in suite.words() and gone not in suite.words()


def test_a_throwing_part_stops_nothing_else(suite):
    suite.js(f"{ME}.blatant(true); window.trouble = 1; 1")
    until(lambda: any("Stopped part of the blatant features" in text for text in suite.log), 20)
    clicks, ticks = suite.js("[Game.cookieClicks, autoTicks]")
    time.sleep(0.6)
    assert suite.js("Game.cookieClicks") > clicks and suite.js("autoTicks") > ticks
    assert suite.js("blatantLog.slice(-1)") == ["stop"] and len(suite.problems) == 1


def test_blatant_does_not_count_for_the_session(suite):
    suite.set(buying="off")
    suite.js(f"{ME}.blatant(true); Game.Earn(1e9); 1")
    time.sleep(2.5)
    suite.js(f"{ME}.blatant(false); 1")
    time.sleep(1.5)
    assert suite.status["session"]["earned"] < 1e6


def test_restore_points_can_be_stored_and_used(suite):
    suite.press("Settings")
    suite.press("Restore points")
    assert "There are none yet." in suite.words()
    suite.press("Store a restore point")
    assert "Stored by you" in suite.words() and suite.js("vaultLog") == ["keep"]
    suite.press("Go back")
    assert "What you have now is stored first" in suite.words(".sheet")
    suite.js(f"[...{suite.find('.sheet')}.querySelectorAll('button')].pop().click(); 1")
    assert suite.js("vaultLog") == ["keep", "hold true", "restore p0", "hold false"]
    time.sleep(2.5)
    assert suite.js("Game.cookiesEarned") > 1e11 and suite.status["session"]["earned"] < 1e6  # the jump isn't something you baked
    suite.press("Show my save as text")
    text = suite.js(f"{suite.find('textarea')}.value")
    assert len(text) > 500 and suite.js(f"Game.LoadSave({json.dumps(text)}) && 1")
    suite.click(*suite.middle(".sheet .row .pill"))  # copying needs a real press
    until(lambda: "Copied" in suite.words(".sheet"))
    suite.press("Done")
    suite.press("Back")
    assert suite.status["page"] == "settings"


def test_shows_the_real_save_while_on_a_copy(suite):
    """The game's own export gives the copy then, so this is the way to the real one."""
    shown = f"{suite.find('textarea')}.value"
    suite.js("Game.cookies = 123; Game.WriteSave(); 1")
    kept = suite.js("localStorage.getItem(Game.SaveTo)")
    suite.press("Suite")
    suite.press("Blatant")
    suite.press("Blatant mode")
    assert "gives you that copy" in suite.words(".master") and "Export save" in suite.js(f"{suite.find('.banner b')}.title")
    suite.js("Game.cookies = 1e40; 1")
    suite.press("Restore points")
    suite.press("Show my save as text")
    assert suite.js(shown) == kept and "your real game, not the copy" in suite.words(".sheet")
    suite.press("Done")
    suite.press("Back to my real game")
    suite.press("Show my save as text")
    assert suite.js(shown) != kept and "copy you are playing" not in suite.words(".sheet")
    suite.press("Done")


def test_facts_keep_their_place_when_a_group_moves_up(suite):
    """The part moves a group up when something needs the player. What they are reading stays where it is."""
    suite.stop()
    suite.js("""window.first = ['Soon']; window.makeFacts = () => { const groups = ['Soon', ...'ABCDEFGH'].sort((a, b) => first.includes(b) - first.includes(a));
        return groups.flatMap(group => [1, 2, 3].map(n => ({ id: group + n, group, label: group + ' ' + n, value: 'x', progress: 0.5, until: null, tone: null, help: 'Help.' }))); }; 1""")
    parts = {**FAKES, "insight": "function makeInsight() { return { read: () => window.makeFacts() }; }"}
    suite.js(f"localStorage.setItem('{STORE}', JSON.stringify({{settings: {{folds: {json.dumps({f'insight/{name}': True for name in 'ABCDEFGH'})}}}}})); 1")
    suite.js(build.outputs(parts)["console.js"] + "\n//# sourceURL=companion.js\n;1")
    suite.press("Insight")
    time.sleep(0.3)
    suite.js(f"{suite.find('.scroll')}.scrollTop = 700; {suite.find('[data-keep=\"pin E2\"]')}.focus({{preventScroll: true}}); 1")
    at = f"{suite.find('[data-fact=E2]')}.getBoundingClientRect().top"
    before = suite.js(at)
    suite.js("first = ['H']; 1")
    until(lambda: suite.js(f"{suite.find('[data-page=insight] .fold')}.textContent").startswith("H"))
    assert suite.js(at) == pytest.approx(before, abs=2)
    assert suite.js("document.querySelector('cookie-clicker-automation').shadowRoot.activeElement.dataset.keep") == "pin E2"


def test_insight_counts_down(suite):
    suite.press("Insight")
    time.sleep(0.3)
    first = suite.words()
    assert "Golden cookie" in first and "Any moment" in first
    assert "Any moment 1:" in first  # the value and the time read as one phrase
    seconds = [int(m) * 60 + int(s) for m, s in re.findall(r"\b(\d):(\d\d)\b", first)]
    time.sleep(3)
    later = [int(m) * 60 + int(s) for m, s in re.findall(r"\b(\d):(\d\d)\b", suite.words())]
    assert seconds[0] - later[0] in (2, 3, 4)
    suite.press("Show Achievements on the Play page")
    suite.press("Play")
    time.sleep(0.4)
    assert "5 of 622" in suite.words()


# With the real parts


@pytest.fixture(scope="module")
def shared_real():
    yield from session_of(None)


@pytest.fixture
def real(shared_real):
    shared_real.fresh()
    return shared_real


def test_every_real_feature_can_be_switched_on_and_off(real):
    if not real.js(f"{ME}.catalogue().length"):
        pytest.skip("the shared parts aren't there yet")
    real.own(Cursor=50, Grandma=20, Farm=10)
    if any(item["tier"] == "blatant" for item in real.js(f"{ME}.catalogue()")):
        assert real.js(f"{ME}.blatant(true)")
    for item in real.js(f"{ME}.catalogue()"):
        if item["type"] == "action":
            continue
        other = {"toggle": True, "range": item.get("max"), "choice": item.get("options", [{}])[-1].get("value")}[item["type"]]
        assert real.set(extras={item["id"]: other}), item["id"]
        time.sleep(0.08)
        real.set(extras={item["id"]: item["default"]})
    assert real.problems == []
    assert not [text for text in real.log if text.startswith("Stopped part")]


def test_the_real_save_is_untouched_by_blatant(real):
    if not real.js("typeof CookieClickerAutomation.status().suite.sandbox === 'boolean'") or not real.js(f"{ME}.blatant(true)"):
        pytest.skip("the shared parts aren't there yet")
    saved = real.js("localStorage.getItem(Game.SaveTo)")
    real.js("Game.Earn(1e50); Game.WriteSave(); Game.Win('Cheated cookies taste awful'); 1")
    assert real.js("localStorage.getItem(Game.SaveTo)") == saved
    real.press("Back to my real game")
    assert real.js("Game.cookies") < 1e9 and not real.js("Game.HasAchiev('Cheated cookies taste awful')")
    assert real.problems == []


# As a Steam mod by itself


OURS = re.compile(r"automation|cookie clicker auto|CookieClickerAutomation", re.IGNORECASE)


def save_text(game):
    return game.js("b64_to_utf8(unescape(Game.WriteSave(1)).split('!END!')[0])")


def test_a_fair_save_contains_nothing_of_ours(shared_real):
    shared_real.fresh()
    time.sleep(1)
    assert not OURS.search(save_text(shared_real))


@pytest.fixture(scope="module")
def steam_mod(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mods") / "cookieClickerAutomationAlone"
    folder.mkdir()
    for name, text in build.outputs().items():
        if name.startswith("steam-mod/"):
            (folder / Path(name).name).write_text(text, encoding="utf-8")
    return folder


ASK = """(() => {
	const root = document.querySelector('cookie-clicker-automation').shadowRoot;
	[...root.querySelectorAll('.nav button')].find(b => b.textContent === 'Suite').click();
	root.querySelector('.master .toggle').click();
	const said = root.querySelector('#ask-text').textContent;
	root.querySelector('.sheet .pill').click();
	return said;
})()"""
HELD = (" Once you use a cheat, the save is marked and Steam gets no more achievements from it, not even fair ones."
        " Without the in-game part, here or on another computer, Steam gets them all.")
SENT = " Steam gets every achievement you win this way, and can’t take them back."


def test_runs_as_a_steam_mod_by_itself(steam_mod):
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    from steam_game import SteamGame

    game = SteamGame(mods=[steam_mod])
    try:
        until(lambda: game.js(f"typeof {ME}") == "object", 15)
        game.js("Game.ClosePrompt(); 1")
        assert game.js("Object.keys(Game.mods)") == ["cookie clicker automation v1 stand alone"]
        until(lambda: game.js("Game.cookieClicks") > 5, 20)  # it waits ten seconds for a save when there is none
        # The game itself lists the mods that are installed. Nothing else of ours may be in a fair save.
        data = [part for part in save_text(game).split("|")[-1].split(";") if OURS.search(part)]
        assert all(part.startswith("META:") for part in data), data
        if not game.js(f"{ME}.catalogue().length"):
            return
        for hold, words in ((False, SENT), (True, HELD)):
            game.js(f"{ME}.set({{ hold_steam: {json.dumps(hold)}, blatant_real: true }}); 1")
            assert game.js(ASK) == "This changes your real game. A restore point is stored first." + words
        game.js(f"{ME}.set('blatant_real', false); 1")
        # Blatant mode keeps its hands off the save file and off Steam.
        game.js("Game.T += 60 * Game.fps; 1")  # for a minute a new game could still be waiting for its save
        assert game.js(f"{ME}.blatant(true) || {ME}.status().suite.problem") is True
        game.settle()
        disk, won = dict(game.disk), list(game.achievements)
        game.js("Game.Earn(1e40); Game.Win('Cheated cookies taste awful'); Game.WriteSave(); 1")
        time.sleep(1)
        game.settle()
        assert game.js("Steam.allowSteamAchievs") is False and game.js(f"{ME}.status().suite.steam_held") is True
        assert dict(game.disk) == disk and list(game.achievements) == won
        game.js(f"{ME}.stopEverything(); 1")
        assert game.js("Game.cookies") < 1e6
        # Taking it out for good brings the real game back first, and Steam hears from it again.
        game.js("Game.T += 60 * Game.fps; 1")
        assert game.js(f"{ME}.blatant(true) && (Game.Earn(1e40), Steam.allowSteamAchievs)") is False
        assert game.js(f"{ME}.stop()") is True
        assert game.js(f"[Game.cookies < 1e6, Steam.allowSteamAchievs, Object.values(Game.modHooks).flat().length, typeof {ME}]") == [True, True, 0, "undefined"]
        assert game.errors == []
    finally:
        game.close()


def test_the_steam_mod_steps_aside_for_the_python_version(steam_mod):
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    from steam_game import SteamGame, write_mod

    from cookie_clicker_automation_v1 import install

    python = write_mod(steam_mod.parent / "python", install.joined_source(1, "x"), ID=STORE)
    game = SteamGame(mods=[steam_mod, python])
    try:
        time.sleep(1)
        assert game.js(f"[typeof {ME}, !!Game.mods['{STORE}'], !!document.querySelector('cookie-clicker-automation')]") == ["undefined", True, False]
    finally:
        game.close()
