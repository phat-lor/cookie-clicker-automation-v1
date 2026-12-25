"""The README picture of the browser panel: Play, Suite and Insight side by side over the cookie planet.

    uv run python docs/art/browser_panel.py <folder with plate-dark.png and plate-light.png>

The real script runs in the real game, in a headless Chromium of its own. Every page of the panel is copied, with its
styles and its lens, into one still page above the plate, so blur, bent rim and shadows are Chromium's own work.
"""

import base64
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / folder) for folder in ("tests", "browser", "src")]
import build
from real_game import RealGame

WIDTH, HEIGHT, SHARP = 1280, 720, 2  # the picture is twice as many pixels
NAMES = {"dark": "browser-panel-dark", "light": "browser-panel-light"}
PAPER = {"dark": "#0D1117", "light": "#FFFFFF"}  # GitHub's page
SETTINGS = {
    "dark": {"hud_theme": "clear", "hud_tint": 0, "hud_blur": 0.12},
    "light": {"hud_theme": "frost", "hud_tint": 0, "hud_blur": 0.12},
}
SHADOW = {
    "dark": "0 26px 54px -16px rgba(0,0,0,.7), 0 2px 10px rgba(0,0,0,.3)",
    "light": "0 28px 48px -22px rgba(112,62,24,.5), 0 2px 12px -2px rgba(80,50,25,.16)",
}
GAP = 34

# What the suite's search is asked for, and what the autopilot has switched on there.
SEARCH = "garden"
AUTOPILOT = {"auto_garden": True, "auto_garden_budget": 15, "auto_garden_mine": False, "auto_garden_soil": False}

# A rich game: a day or two of play, with most of what the panel can talk about.
RICH = """
	Game.season = Game.baseSeason = '';
	Game.ObjectsById.forEach((me, i) => {
		me.amount = me.bought = me.highest = [312, 300, 260, 250, 241, 230, 217, 205, 200, 184, 172, 163, 150, 128, 110, 94, 61, 27, 6, 0][i];
		me.free = 0;
		me.level = [6, 4, 9, 3, 2, 5, 4, 5, 1][i] || 0;
		if (me.amount) me.buyFunction();
	});
	for (const me of Object.values(Game.Upgrades)) if (me.unlocked && me.pool === '') me.bought = 1;
	for (const name of ['Legacy', 'Heavenly chip secret', 'Heavenly cookie stand', 'Heavenly bakery', 'Heavenly confectionery', 'Heavenly key', 'How to bake your dragon', 'Lucky day', 'Serendipity', 'Get lucky',
		'A crumbly egg', 'A festive hat', 'Kitten helpers', 'Kitten workers', 'Kitten engineers', 'Kitten overseers', 'Kitten managers', 'Kitten accountants']) Game.Upgrades[name].unlocked = Game.Upgrades[name].bought = 1;
	for (const it of Object.values(Game.Achievements)) if (it.pool !== 'shadow' && it.id < 330) Game.Win(it.name);
	for (const name of Game.santaDrops.concat("Santa's dominion")) Game.Upgrades[name].unlocked = Game.Upgrades[name].bought = 1;
	Game.dragonLevel = 12; Game.santaLevel = 14;
	Game.prestige = 412; Game.heavenlyChips = 84; Game.cookiesReset = 7.0e19; Game.cookiesEarned = 6.4e23;
	Game.lumps = 23; Game.lumpsTotal = 61; Game.goldenClicks = 1284; Game.goldenClicksLocal = 173; Game.missedGoldenClicks = 4;
	Game.CalculateGains(); Game.CalculateGains(); Game.RebuildUpgrades(); Game.LoadMinigames(); Game.CloseNotes(); Game.killShimmers(); 1"""

# The clock says 9:41 in every picture, whenever it is made.
CLOCK = """{ const Real = Date, now = new Real(), shift = new Real(now.getFullYear(), now.getMonth(), now.getDate(), 9, 41) - now;
	window.Date = class extends Real { constructor(...given) { given.length ? super(...given) : super(Real.now() + shift); } static now() { return Real.now() + shift; } };
	Game.time = Date.now(); Game.startDate += shift; Game.fullDate += shift; Game.lumpT = Date.now() - Game.lumpRipeAge - 60000; } 1"""

# Buys whatever pays off soon, as the script would in a few hours. Then it fills the bank for Lucky cookies, three quarters full.
GROW = """(() => {
	Game.cookies = 1e60;
	for (let n = 0; n < 1500; n++) {
		const best = CookieClickerAutomation.advice()[0];
		if (best.payback > 2800) break;
		(best.kind === 'building' ? Game.Objects : Game.Upgrades)[best.name].buy(1);
		Game.CalculateGains();
		Game.RebuildUpgrades();
	}
	Game.cookies = (Game.unbuffedCps * 42000 + CookieClickerAutomation.advice()[0].price) * 0.74;
	return true;
})()"""

# Hangs a copy of the panel, as it is now, over the plate.
COPY = """((scale, left, top) => {
	const panel = document.querySelector('cookie-clicker-automation').shadowRoot, host = document.createElement('div');
	const root = host.attachShadow({ mode: 'open' });
	root.append(...[...panel.childNodes].map(node => node.cloneNode(true)));
	document.getElementById('still').append(host);
	const copy = root.querySelector('.panel'), shade = document.createElement('div'), box = { left: left + 'px', top: top + 'px' };
	Object.assign(copy.style, box, { boxShadow: 'none' });
	Object.assign(shade.style, box, { position: 'absolute', width: copy.offsetWidth + 'px', height: copy.offsetHeight + 'px', borderRadius: 28 * scale + 'px', boxShadow: SHADOW });
	document.getElementById('scene').append(shade);  // under the glass, which only shows what is outside of its own shape
	return copy.offsetWidth;
})"""

# The plate fills the width and keeps its lower edge. All four edges end in the colour of the page.
STILL = """(() => {
	const still = document.createElement('div'), scene = document.createElement('div');
	still.id = 'still';
	still.style.cssText = 'position:fixed;inset:0;z-index:2147483647;overflow:hidden;background:PAPER';
	scene.id = 'scene';
	const fade = way => `linear-gradient(${way}, transparent 2px, #000 60px, #000 calc(100% - 60px), transparent calc(100% - 2px))`;
	scene.style.cssText = `position:absolute;inset:0;background:url("PLATE") 50% 100% / 100% auto no-repeat;mask:${fade('to right')},${fade('to bottom')};mask-composite:intersect`;
	still.append(scene);
	document.body.append(still);
	return new Promise(done => { const image = new Image(); image.onload = () => done(true); image.src = 'PLATE'; });
})()"""
ME = "CookieClickerAutomation"
PAGES = {"Play": (1, 1.1), "Insight": (2, 1.0), "Suite": (0, 1.0)}  # its place from the left, and its size


def start():
    """The game with the script in it, both of them well under way."""
    game = RealGame(0, "x", "// no mod")
    game.js("Game.ClosePrompt(); Game.prefs.autosave = 0; Game.Notify = () => {}; 1")
    game.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=HEIGHT, deviceScaleFactor=SHARP, mobile=False)
    game.js(RICH)
    game.js(CLOCK)
    game.js(build.outputs()["console.js"] + "\n;1")
    game.js(f"{ME}.set({{ reminders: false }}); 1")
    for _ in range(9):  # what it caught so far
        game.js("for (const kind of ['golden', 'golden', 'golden', 'reindeer']) new Game.shimmer(kind, { noWrath: true, type: 'multiply cookies' }); 1")
        time.sleep(0.6)
    game.js("Game.lumpT = Date.now() - Game.lumpRipeAge - 60000; Game.cookies = 0; 1")
    time.sleep(6)
    return game


def turn_to(game, page):
    """Get a page ready the way a player would see it."""
    if page == "Play":  # saving up, just after some purchases and a golden cookie
        game.js(f"{ME}.set({{ extras: {{ auto_garden: false }} }}); {ME}.start(); Game.cookies = 1e60; 1")
        time.sleep(0.9)
        for _ in range(2):  # the second time for what the first one opened
            game.js(GROW)
            time.sleep(1.2)
        game.js("new Game.shimmer('golden', { noWrath: true, type: 'multiply cookies' }); 1")
        time.sleep(0.8)
    if page == "Suite":  # paused until the copy is made, or the gardener would start at once
        game.js(f"{ME}.pause(); {ME}.set({{ extras: {json.dumps(AUTOPILOT)} }}); 1")
    panel = "document.querySelector('cookie-clicker-automation').shadowRoot"
    game.js(f"[...{panel}.querySelectorAll('.nav button')].find(button => button.textContent === '{page}').click(); 1")
    words = SEARCH if page == "Suite" else ""
    game.js(f"{{ const field = {panel}.querySelector('.find input'); field.value = '{words}'; field.dispatchEvent(new Event('input')); }} 1")
    time.sleep(0.7)


def picture(game, theme, plate):
    game.js(STILL.replace("PAPER", PAPER[theme]).replace("PLATE", plate.resolve().as_uri()))
    game.js(f"{ME}.set({json.dumps(SETTINGS[theme])}); 1")
    widths = [326 * scale for _, scale in sorted(PAGES.values())]
    margin = (WIDTH - sum(widths) - 2 * GAP) / 2
    for page, (place, scale) in PAGES.items():
        game.js(f"{ME}.set({{ hud_scale: {scale} }}); 1")
        turn_to(game, page)
        game.js(f"{ME}.start(); {COPY.replace('SHADOW', json.dumps(SHADOW[theme]))}({scale}, {margin + sum(widths[:place]) + place * GAP}, {(HEIGHT - 562 * scale) / 2})")
    time.sleep(0.8)
    shot = base64.b64decode(game.call("Page.captureScreenshot", format="png")["data"])
    game.js("document.getElementById('still').remove(); 1")
    return cv2.imdecode(np.frombuffer(shot, np.uint8), cv2.IMREAD_COLOR)


def save(image, theme):
    """Best quality that stays under 700 KB. The rim of the picture has to be the colour of GitHub's page."""
    paper = np.array([int(PAPER[theme][i:i + 2], 16) for i in (5, 3, 1)])
    rim = np.concatenate([image[0], image[-1], image[:, 0], image[:, -1]])
    assert np.abs(rim.astype(int) - paper).max() <= 1, f"the {theme} edge is not the colour of the page"
    path = HERE.parent / "readme" / f"{NAMES[theme]}.webp"
    for quality in range(92, 60, -2):
        done, data = cv2.imencode(".webp", image, [cv2.IMWRITE_WEBP_QUALITY, quality])
        if done and len(data) <= 700_000:
            path.write_bytes(data)
            return print(f"{path}: {image.shape[1]} x {image.shape[0]}, {len(data) // 1000} KB, quality {quality}")
    raise SystemExit("It doesn't fit in 700 KB")


if __name__ == "__main__":
    plates = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "scenes"
    game = start()
    try:
        for theme in PAPER:
            save(picture(game, theme, plates / f"plate-{theme}.png"), theme)
    finally:
        game.close()
