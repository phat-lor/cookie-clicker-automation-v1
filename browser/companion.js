// Cookie Clicker Automation v1, the browser version.
// Out of the box it plays fair: it clicks, catches cookies, and buys with cookies in the bank.
// Autopilot and blatant mode are extras that stay off until you switch them on.
// It talks to no other site. All it loads are the game's own pictures, from the game's own server.
// To stop it: CookieClickerAutomation.stop()
(function () {
	'use strict';
	const VERSION = '1.0', HOST = '__HOST__';  // console, userscript or steam
	const GLOBAL = 'CookieClickerAutomation';
	const STORE = 'cookie clicker automation v1';  // its own settings, kept apart from the game's save
	const PYTHON_MOD = 'cookie clicker automation v1';
	const TAG = 'cookie-clicker-automation';

	// ---------------------------------------------------------------- Settings

	const DEFAULTS = {
		start_paused: false, big_cookie: true, rate: 10,
		golden: true, golden_first: false, reindeer: true, presents: true, wrath: false, fortunes: true, lumps: true, keep_veil: true,
		buying: 'auto', buy_buildings: true, buy_upgrades: true, reserve_minutes: 0, ask_big: false, lucky_bank: true,
		reminders: true, alert_golden: false, alert_combo: false, alert_sound: true, blatant_real: false, hold_steam: true,
		hud_theme: 'smoke', hud_scale: 1, hud_tint: 0.4, hud_blur: 0.5, hud_lens: true, hud_solid: false, hud_compact: false,
		hud_events: true, hud_flash: true, hud_x: -1, hud_y: -1
	};
	// The game ignores clicks less than 20 ms apart, so 45 a second is a safe top speed.
	const RANGES = { rate: [1, 45], reserve_minutes: [0, 120], hud_scale: [0.8, 1.6], hud_tint: [0, 1], hud_blur: [0, 1] };
	const CHOICES = { buying: ['off', 'ask', 'auto'], hud_theme: ['smoke', 'clear', 'frost', 'honey'] };
	const SHORTCUTS = {
		hide: ['Show or hide this panel', 'Shift+KeyH'],
		toggle: ['Start or pause', 'Shift+KeyP'],
		panic: ['Stop everything at once', 'Shift+KeyX']
	};
	const EXTRA = /^(auto|blatant)_[a-z0-9_]{1,40}$/;  // names of the suite's own items
	const COMBO = /^((Alt\+)?(Shift\+)?[A-Za-z0-9]{1,20}(\|.{1,12})?)?$/;

	const own = (thing, key) => Object.prototype.hasOwnProperty.call(thing, key);
	const usualKeys = () => Object.fromEntries(Object.keys(SHORTCUTS).map(name => [name, SHORTCUTS[name][1]]));
	const settings = { ...DEFAULTS, extras: {}, keys: usualKeys(), folds: {}, pins: [] };
	let dismissed = [];

	/** Set one value if it makes sense. Returns whether it was accepted. */
	function apply(key, value) {
		if (own(LISTS, key)) return LISTS[key](value);
		if (!own(DEFAULTS, key) || typeof value !== typeof DEFAULTS[key]) return false;
		if (typeof value === 'number') {
			if (!isFinite(value)) return false;
			const [low, high] = RANGES[key] || [-1, 100000];
			value = Math.min(high, Math.max(low, value));
		} else if (CHOICES[key] && !CHOICES[key].includes(value)) return false;
		settings[key] = value;
		return true;
	}

	/** Copy the entries that pass a check into one of the settings that hold several values. */
	const merge = (name, fits) => value => {
		if (!value || typeof value !== 'object') return false;
		for (const key of Object.keys(value)) if (fits(key, value[key])) settings[name][key] = value[key];
		return true;
	};
	const simple = value => typeof value === 'boolean' || (typeof value === 'number' && isFinite(value)) || (typeof value === 'string' && value.length <= 60);
	const LISTS = {
		extras: merge('extras', (key, value) => EXTRA.test(key) && simple(value)),
		keys: merge('keys', (key, value) => own(SHORTCUTS, key) && typeof value === 'string' && COMBO.test(value)),
		folds: merge('folds', (key, value) => key.length <= 60 && typeof value === 'boolean'),
		pins: value => {
			if (!Array.isArray(value)) return false;
			settings.pins = value.filter(id => typeof id === 'string' && id.length <= 60).slice(0, 3);
			return true;
		}
	};

	function load() {
		try {
			const saved = JSON.parse(localStorage.getItem(STORE)) || {};
			for (const key in saved.settings) apply(key, saved.settings[key]);
			if (Array.isArray(saved.dismissed)) dismissed = saved.dismissed.filter(id => typeof id === 'string').slice(-50);
		} catch (problem) { /* nothing saved yet, or saving is blocked */ }
	}

	function save() {
		try { localStorage.setItem(STORE, JSON.stringify({ settings, dismissed })); } catch (problem) { /* saving is blocked */ }
	}

	function change(values) {
		const accepted = Object.keys(values).filter(key => apply(key, values[key]));
		if (!accepted.length) return accepted;
		save();
		if (accepted.includes('rate')) clock.pace();
		if (accepted.some(key => /^(buy|reserve|ask_big|lucky)/.test(key))) replan();
		if (accepted.includes('extras')) suite.apply();
		if (accepted.includes('hold_steam')) suite.holdSteam(suite.on && settings.hold_steam);
		suite.releaseSteam();
		hud.sync();
		return accepted;
	}

	/** Everything back to how it came, except where the panel is. */
	function resetAll() {
		suite.switchOff();
		const { hud_x, hud_y } = settings;
		settings.extras = {};
		settings.folds = {};
		change({ ...DEFAULTS, hud_x, hud_y, extras: {}, keys: usualKeys(), pins: [] });
	}

	// ---------------------------------------------------------------- What a purchase is worth
	// The game's own Game.CalculateGains hands out achievements, so it is never called with made-up amounts.
	// This asks the game's plain formulas instead and works out the rest, without changing anything.

	const has = name => Game.Has(name);
	const NEVER = new Set([
		'Bingo center/Research facility', 'One mind', 'Communal brainsweep', 'Elder Pact', 'Elder Pledge', 'Elder Covenant',
		'Revoke Elder Covenant', 'Sacrificial rolling pins',  // research and the Grandmapocalypse
		'Festive biscuit', 'Ghostly biscuit', 'Lovesick biscuit', "Fool's biscuit", 'Bunny biscuit',  // seasons
		'A crumbly egg',  // the dragon
		'Chocolate egg'  // hands out cookies once, so when to open it is up to the player
	]);
	const PRODUCTION = {
		'Increased merriness': 1.15, 'Improved jolliness': 1.15, 'A lump of coal': 1.01, 'An itchy sweater': 1.01, "Santa's dominion": 1.2,
		'Fortune #100': 1.01, 'Fortune #101': 1.07, 'Dragon scale': 1.03, 'Wrinkler ambergris': 1.06
	};
	for (const egg of ['Chicken', 'Duck', 'Turkey', 'Quail', 'Robin', 'Ostrich', 'Cassowary', 'Shark', 'Turtle']) PRODUCTION[egg + ' egg'] = 1.01;
	for (const egg of ['Salmon roe', 'Frogspawn', 'Ant larva']) PRODUCTION[egg] = 1.01;
	const KITTENS = {
		'Kitten helpers': 0.1, 'Kitten workers': 0.125, 'Kitten engineers': 0.15, 'Kitten overseers': 0.175, 'Kitten managers': 0.2,
		'Kitten accountants': 0.2, 'Kitten specialists': 0.2, 'Kitten experts': 0.2, 'Kitten consultants': 0.2,
		'Kitten assistants to the regional manager': 0.175, 'Kitten marketeers': 0.15, 'Kitten analysts': 0.125,
		'Kitten executives': 0.115, 'Kitten admins': 0.11, 'Kitten strategists': 0.105, 'Kitten angels': 0.1, 'Fortune #103': 0.05
	};
	const HEAVENLY = ['Heavenly chip secret', 'Heavenly cookie stand', 'Heavenly bakery', 'Heavenly confectionery', 'Heavenly key'];
	const FINGERS = { 'Million fingers': 5, 'Billion fingers': 10 };
	for (const n of ['Trillion', 'Quadrillion', 'Quintillion', 'Sextillion', 'Septillion', 'Octillion', 'Nonillion', 'Decillion', 'Undecillion']) FINGERS[n + ' fingers'] = 20;
	FINGERS['Unshackled cursors'] = 25;
	const MICE = ['Plastic', 'Iron', 'Titanium', 'Adamantium', 'Unobtainium', 'Eludium', 'Wishalloy', 'Fantasteel', 'Nevercrack',
		'Armythril', 'Technobsidian', 'Plasmarble', 'Miraculite', 'Aetherice', 'Omniplast'].map(n => n + ' mouse').concat('Fortune #104');
	const CLICKING = { "Santa's helpers": 1.1, 'Cookie egg': 1.1, 'Halo gloves': 1.1, 'Dragon claw': 1.03 };
	const DOUBLES = ['Reinforced index finger', 'Carpal tunnel prevention cream', 'Ambidextrous'];

	// Worth that no formula covers: a guess, as a share of the income.
	const GUESSES = {
		'Golden goose egg': [0.04, 'golden cookies come a little more often'], 'Dragon fang': [0.03, 'golden cookies give more'],
		'A festive hat': [0.1, 'it unlocks something new'],
		'Reindeer baking grounds': [0.2, 'reindeer come more often', 'christmas'], 'Weighted sleighs': [0.01, 'reindeer are easier to catch', 'christmas'],
		'Ho ho ho-flavored frosting': [0.2, 'reindeer give more', 'christmas'], 'Season savings': [0.01, 'buildings get cheaper'],
		'Toy workshop': [0.02, 'upgrades get cheaper'], 'Faberge egg': [0.02, 'everything gets cheaper'],
		'Century egg': [0.05, 'it grows over time']
	};
	const OTHER_GUESS = [0.01, "its effect isn't plain production"];

	// Golden cookies pay so much that the plain income is only a part of what is really earned. This is how many times more,
	// for owning 0, 1 and 2 of the upgrades that bring more of them. "Get lucky" makes their effects last long enough to
	// overlap, hence the jump. Measured in whole simulated games, see tools/benchmark.
	const GOLDEN_TIMES = [2, 3.5, 6.5], WITH_GET_LUCKY = [3.5, 6, 25];
	const GOLDEN_UPGRADES = {
		'Lucky day': 'golden cookies come twice as often', 'Serendipity': 'golden cookies come twice as often',
		'Get lucky': 'effects last long enough to overlap'
	};

	const godLevel = god => (Game.hasGod && Game.hasGod(god)) || 0;

	/** A click on a golden cookie breaks the shimmering veil and sends Holobore away. The player put those there. */
	const leavesGolden = () => holdingVeil() || godLevel('asceticism') > 0;
	const moreGolden = () => (has('Lucky day') ? 1 : 0) + (has('Serendipity') ? 1 : 0);

	/** How many times the plain income is really earned. */
	function goldenTimes() {
		if (!Game.goldenClicks || has('Golden switch [off]') || leavesGolden()) return 1;
		return (has('Get lucky') ? WITH_GET_LUCKY : GOLDEN_TIMES)[moreGolden()];
	}

	/** Run a sum as if something were owned. Nothing else runs in between, and it is always put back. */
	function pretend(thing, field, value, sum) {
		const real = thing[field];
		thing[field] = value;
		try { return sum(); } finally { thing[field] = real; }
	}

	function milkPower() {
		return (has("Santa's milk and cookies") ? 1.05 : 1) * (1 + Game.auraMult('Breath of Milk') * 0.05)
			* [1, 1.1, 1.05, 1.03][godLevel('mother')] * Game.eff('milk');
	}

	function kittenPower() {
		const milk = Game.milkProgress * milkPower();
		let power = 1;
		for (const name in KITTENS) if (has(name)) power *= 1 + milk * KITTENS[name];
		return power;
	}

	/** What the game's formulas say one building of each kind makes, before anything that multiplies all of them. */
	function eachMakes() {
		const levels = Game.ascensionMode !== 1, relief = has('Milkhelp&reg; lactose intolerance relief tablets');
		return Game.ObjectsById.map(me => {
			let each = me.cps(me);
			if (levels) each *= 1 + me.level * 0.01;
			if (me.id === 1 && relief) each *= 1 + 0.05 * Game.milkProgress * milkPower();
			return each;
		});
	}

	/** What a click without buffs is made of: its own cookies, a share of the production, and what multiplies both. */
	function clickMakes() {
		let fingers = has('Thousand fingers') ? 0.1 : 0, others = -Game.Objects.Cursor.amount, times = 1;
		for (const name in FINGERS) if (has(name)) fingers *= FINGERS[name];
		for (const name in Game.Objects) others += Game.Objects[name].amount;
		for (const name in CLICKING) if (has(name)) times *= CLICKING[name];
		if (has('Aura gloves')) times *= 1 + 0.05 * Math.min(Game.Objects.Cursor.level, has('Luminous gloves') ? 20 : 10);
		times *= Game.eff('click') * [1, 1.15, 1.1, 1.05][godLevel('labor')] * (1 + Game.auraMult('Dragon Cursor') * 0.05);
		return { own: Math.pow(2, DOUBLES.filter(has).length) + fingers * others, share: MICE.filter(has).length * 0.01, times };
	}

	const measure = () => ({ each: eachMakes(), amounts: Game.ObjectsById.map(me => me.amount), click: clickMakes() });

	/** How many times more everything makes with an upgrade. */
	function multiplies(upgrade) {
		const name = upgrade.name;
		if (upgrade.pool === 'cookie') return 1 + (typeof upgrade.power === 'function' ? upgrade.power(upgrade) : upgrade.power) * 0.01;
		if (KITTENS[name]) return 1 + Game.milkProgress * milkPower() * KITTENS[name];
		if (name === "Santa's legacy") return 1 + (Game.santaLevel + 1) * 0.03;
		if (name === "Santa's milk and cookies") return pretend(upgrade, 'bought', 1, kittenPower) / kittenPower();
		if (HEAVENLY.includes(name) && Game.ascensionMode !== 1) {
			const share = () => 1 + Game.prestige * 0.01 * Game.heavenlyPower * Game.GetHeavenlyMultiplier();
			return pretend(upgrade, 'bought', 1, share) / share();
		}
		return PRODUCTION[name] || 1;
	}

	/** Things the fair tier leaves to the player: switches, research, seasons, and anything that asks or costs more than cookies. */
	function forbidden(upgrade) {
		return NEVER.has(upgrade.name) || (upgrade.pool !== '' && upgrade.pool !== 'cookie') || upgrade.priceLumps > 0
			|| !!upgrade.clickFunction || !!upgrade.choicesFunction || !!upgrade.canBuyFunc || !!upgrade.toggleInto || setAside(upgrade);
	}

	/** The player can put upgrades in a vault, once they own the checklist for it. */
	const setAside = upgrade => !!has('Inspired checklist') && upgrade.isVaulted();

	/** Cursors have milestones of their own, written out in the game's code for buying one. Read once, as [count, what, name]. */
	let cursorSteps = null;
	function stepsOfCursors(what) {
		if (!cursorSteps) {
			cursorSteps = [];
			for (const [, count, kind, names] of String(Game.Objects.Cursor.buyFunction).matchAll(/this\.amount>=(\d+)\) Game\.(Win|Unlock)\(([^;]*)\)/g))
				for (const [, name] of names.matchAll(/'((?:\\.|[^'\\])*)'/g)) cursorSteps.push([+count, kind, name.replace(/\\(.)/g, '$1')]);
		}
		return cursorSteps.filter(step => step[1] === what);
	}

	/** The upgrades that owning enough of a building opens, as [count, upgrade], if nothing else is missing. */
	function openers(me) {
		if (me.id === 0) return stepsOfCursors('Unlock').map(([count, , name]) => [count, Game.Upgrades[name]]);
		const steps = Object.values(me.tieredUpgrades).map(upgrade => [Game.Tiers[upgrade.tier].unlock, upgrade]);
		for (const upgrade of me.synergies) {
			const tier = Game.Tiers[upgrade.tier], other = upgrade.buildingTie1 === me ? upgrade.buildingTie2 : upgrade.buildingTie1;
			if (has(tier.req) && other.amount >= tier.unlock) steps.push([tier.unlock, upgrade]);
		}
		if (me.grandma && Game.Objects.Grandma.amount > 0) steps.push([Game.SpecialGrandmaUnlock, me.grandma]);
		return steps;
	}

	/** The next count of a building that opens an upgrade worth having, and what it opens. */
	function nextOpening(me) {
		const ahead = openers(me).filter(([count, upgrade]) => count > me.amount && upgrade && !upgrade.unlocked && !upgrade.bought);
		const next = Math.min(...ahead.map(([count]) => count));
		const upgrades = ahead.filter(([count, upgrade]) => count === next && !forbidden(upgrade) && wanted(upgrade)).map(([, upgrade]) => upgrade);
		return upgrades.length ? { more: next - me.amount, upgrades } : null;
	}

	/** How many achievements some more of a building would win. Each one is a bit of milk, which kittens turn into cookies. */
	function newAchievements(me, more) {
		const steps = me.id === 0 ? stepsOfCursors('Win').map(([count, , name]) => [count, Game.Achievements[name]])
			: Object.values(me.tieredAchievs).map(prize => [Game.Tiers[prize.tier].achievUnlock, prize]);
		return steps.filter(([count, prize]) => count > me.amount && count <= me.amount + more && prize && !prize.won && Game.CountsAsAchievementOwned(prize.pool)).length;
	}

	/** The income now, in numbers that golden cookies don't sway, and what a change would add to it. */
	function bakery(clicks) {
		const before = measure(), { own, share, times: often } = before.click, kittens = kittenPower();
		const made = before.each.reduce((sum, each, i) => sum + each * before.amounts[i], 0), all = Game.buildingCps + (has('"egg"') ? 9 : 0);
		// Gods work on the buildings, the rest on everything. The game's own total already has both.
		const cps = Game.unbuffedCps, gods = made > 0 && Game.buildingCps > 0 ? Game.buildingCps / made : 1, shared = all > 0 ? cps / all : Game.globalCpsMult;

		/** Adds up the differences, because in a rich bakery a small one would drown in the rounding of the totals. */
		function gain(after, times = 1, extra = 0) {
			const built = after.each.reduce((sum, each, i) => sum + (each * after.amounts[i] - before.each[i] * before.amounts[i]), 0);
			const more = (built * gods + extra) * shared * times + cps * (times - 1), { click } = after;
			return more + clicks * (click.times * (click.own - own + click.share * more + (click.share - share) * cps) + (click.times - often) * (own + share * cps));
		}
		/** Whether the formulas know about a change at all, even if it adds nothing now. */
		const known = after => after.each.some((each, i) => each !== before.each[i]) || ['own', 'share', 'times'].some(key => after.click[key] !== before.click[key]);
		/** What some more of a building add, with the upgrades that opens and the achievements it wins. */
		function growth(me, more, upgrades = []) {
			const milk = newAchievements(me, more) / 25;
			let sum = () => gain(measure(), milk ? kittenPower() / kittens : 1);
			for (const upgrade of upgrades) { const inner = sum; sum = () => pretend(upgrade, 'bought', 1, inner); }
			return pretend(Game, 'milkProgress', Game.milkProgress + milk, () => pretend(me, 'amount', me.amount + more, sum));
		}
		return { now: cps + clicks * often * (own + share * cps), before, gain, known, growth };
	}

	/** What an upgrade adds, and why if that is a guess. */
	function worth(upgrade, shop) {
		const times = multiplies(upgrade);
		if (times !== 1) return [shop.gain(shop.before, times)];
		if (upgrade.name === '"egg"') return [shop.gain(shop.before, 1, 9)];
		const after = pretend(upgrade, 'bought', 1, measure);
		if (shop.known(after) || FINGERS[upgrade.name]) return [shop.gain(after)];  // more fingers do nothing before the first thousand
		const [share, why] = guess(upgrade);
		return [share * shop.now, why];
	}

	/** What an upgrade is worth that no formula covers: a share of the income, and why. */
	function guess(upgrade) {
		const golden = GOLDEN_UPGRADES[upgrade.name];
		if (golden) return [pretend(upgrade, 'bought', 1, goldenTimes) / goldenTimes() - 1, golden];
		const [share, why, season] = GUESSES[upgrade.name] || OTHER_GUESS;
		return [season && Game.season !== season ? 0 : share, why];
	}

	const titleOf = thing => plain(thing.dname || thing.name);
	const better = (a, b) => a.rank - b.rank || a.price - b.price;

	/** Everything on offer, best first. The lowest price / income + price / extra income wins: that is the order in which
	 *  any two purchases are done soonest. A building also counts as a package, with enough of them to open its next upgrade
	 *  and that upgrade. If that is the better deal, the first building of it is what to buy. */
	function advice() {
		const clicks = settings.big_cookie && !holdingVeil() ? settings.rate : 0;  // also while paused, so Start changes no offer
		const shop = bakery(clicks), golden = goldenTimes(), offers = [];
		const deal = (kind, thing, cost, gain, more) => ({
			kind, name: thing.name, title: titleOf(thing), price: thing.getPrice(), gain, payback: cost / gain / golden, ...more,
			rank: shop.now > 0 ? cost / shop.now + cost / gain : Infinity  // without any income the cheapest comes first
		});
		const add = (...deals) => {
			const [best] = deals.filter(it => it && it.gain > 0 && isFinite(it.payback) && wanted(it)).sort(better);
			if (best) offers.push(best);
		};
		if (settings.buy_buildings) for (const me of Object.values(Game.Objects)) {
			const next = settings.buy_upgrades && nextOpening(me);
			add(deal('building', me, me.getPrice(), shop.growth(me, 1)), next && deal('building', me,
				me.getSumPrice(next.more) + next.upgrades.reduce((sum, upgrade) => sum + upgrade.getPrice(), 0),
				shop.growth(me, next.more, next.upgrades), { opens: next.upgrades.map(titleOf), more: next.more }));
		}
		if (settings.buy_upgrades) for (const me of Object.values(Game.UpgradesInStore)) {
			if (me.bought || !me.unlocked || forbidden(me)) continue;
			const [gain, why] = worth(me, shop);
			add(deal('upgrade', me, me.getPrice(), gain, { guess: why }));
		}
		offers.sort(better);
		offers.income = shop.now;
		return offers;
	}

	// ---------------------------------------------------------------- Buying

	const BIG_SECONDS = 600, SMALL_CHANGE = 1000, PATIENCE = 60000;
	const GAP = 90;  // milliseconds between purchases, a little less than the beat of the clock
	const BETTER_GOLDEN = [...Object.keys(GOLDEN_UPGRADES), 'Golden goose egg'];
	let target = null, asked = null, nextPlan = 0, nextBuy = 0, told = null, income = 0;
	const skipped = new Map();

	function replan() { nextPlan = 0; asked = null; }

	function isBig(offer) {
		if (offer.kind === 'building' && Game.Objects[offer.name].amount === 0) return true;
		if (BETTER_GOLDEN.includes(offer.name) || offer.name.startsWith('Kitten ')) return true;
		return offer.price > Math.max(SMALL_CHANGE, BIG_SECONDS * income);
	}

	/** "Lucky!" pays 15% of the bank, up to 900 seconds of income. Keep enough for that once it pays better than buying. */
	function luckyBank(payback) {
		if (!settings.lucky_bank || goldenTimes() === 1) return 0;
		if (has('Get lucky') && moreGolden() === 2 && payback > 2600) return 42000 * Game.unbuffedCps;  // seven times as much in a Frenzy
		return payback > 6000 * [447, 232, 121][moreGolden()] / (900 * 0.42) ? 6000 * Game.unbuffedCps : 0;
	}

	/** The gardener of the suite pays for seeds from the same bank. He gets an hour of income once buying takes longer than that
	 *  to pay off. Before, the income still grows so fast that keeping it back would only make him poorer. */
	const gardenFund = payback => payback > 3600 && settings.extras.auto_garden === true && Game.ascensionMode !== 1
		&& Game.isMinigameReady(Game.Objects.Farm) ? 3600 * Game.unbuffedCps : 0;

	/** Cookies to leave in the bank when buying something, and why. Only the biggest need counts. */
	function reserve(offer) {
		return [
			[0, ''],
			[settings.reserve_minutes * 60 * Game.unbuffedCps, `Keeps ${settings.reserve_minutes}\u00a0min of income back. `],
			[offer ? gardenFund(offer.payback) : 0, 'Keeps an hour of income for the garden. '],
			// Upgrades that make golden cookies better are worth more than one full "Lucky!".
			[offer && !BETTER_GOLDEN.includes(offer.name) ? luckyBank(offer.payback) : 0, 'Fills the bank for Lucky cookies first. ']
		].reduce((most, need) => need[0] > most[0] ? need : most);
	}
	const needed = offer => offer.price + reserve(offer)[0];
	const affordable = offer => Game.cookies >= needed(offer);
	const mustAsk = offer => settings.buying === 'ask' || (settings.ask_big && isBig(offer));

	function wanted(thing) {
		const until = skipped.get(thing.name);
		return !until || until < Date.now();
	}

	/** Buy exactly one, at the price that was planned or less. The store's Sell mode and amount stay as they are. */
	function purchase(kind, name, most) {
		const thing = kind === 'building' ? Game.Objects[name] : Game.Upgrades[name];
		if (!thing || busy() || !suite.keptFirst()) return false;
		const price = thing.getPrice();
		if (price > Game.cookies || price > most) return false;
		if (kind === 'building') {
			const before = thing.amount, mode = Game.buyMode;
			Game.buyMode = 1;  // in Sell mode the game's buy() would sell instead
			try { thing.buy(1); } finally { Game.buyMode = mode; }
			Game.storeToRefresh = 1;  // show the prices for the player's own mode again
			if (thing.amount !== before + 1) return false;
		} else {
			if (!thing.unlocked || thing.bought || forbidden(thing)) return false;
			thing.buy();
			if (!thing.bought) return false;
		}
		tally('bought');
		note('bought', `Bought ${plain(thing.dname || name)} for ${say(price)}`);
		return true;
	}

	const buyOffer = offer => purchase(offer.kind, offer.name, offer.price * 1.001 + 1);

	/** Plans once a second, and buys as soon as the bank allows. Up to ten a second, because income comes in bursts. */
	function shop(now) {
		if (settings.buying === 'off') { target = null; return; }
		const due = running && target && now >= nextBuy && !mustAsk(target) && affordable(target);
		if ((now < nextPlan && !due) || Game.recalculateGains) return;  // the game has to count the last purchase first
		nextPlan = now + 1000;
		const buy = offer => { nextPlan = nextBuy = now + (buyOffer(offer) ? GAP : 1000); };
		const offers = advice();
		income = offers.income;
		// An open question stays on the same thing until it is answered, so a button never changes under the pointer.
		const open = asked && offers.find(offer => offer.name === asked.name);
		const stays = open && mustAsk(open) && Game.cookies >= open.price;
		if (!stays) asked = null;
		target = stays ? open : offers[0] || null;
		if (!target || !(stays || affordable(target))) return;
		if (!mustAsk(target)) { if (running) buy(target); return; }
		if (!asked) asked = { name: target.name, since: now };
		if (settings.buying === 'ask' || !running || now - asked.since < PATIENCE) return;
		// Nothing stalls while a big purchase waits: buy small things with what is left over.
		const small = offers.find(offer => !isBig(offer));
		if (small && Game.cookies - small.price >= needed(target)) buy(small);
	}

	/** The player's yes or no to the purchase that is waiting. What came of it shows for a moment, so a double click counts once. */
	function answer(yes, name) {
		if (!target || target.name !== name) return;
		const now = Date.now(), question = nextUp(), done = !yes || buyOffer(target);
		if (!yes) skipped.set(name, now + 600000);
		told = {
			...question, ask: false, until: now + (done ? 700 : 2500),
			detail: !yes ? 'Skipped for ten minutes.' : done ? 'Bought.' : 'That didn’t go through. Try again in a moment.'
		};
		target = null;
		replan();
		nextPlan = told.until;
		hud.render();
	}

	function nextUp() {
		if (told && Date.now() < told.until) return told;
		if (!target) return null;
		const [kept, why] = asked && asked.name === target.name ? [0, ''] : reserve(target);
		const cost = target.price + kept, ready = Game.cookies >= cost;
		return {
			name: target.name, title: target.title, price: say(target.price), progress: Math.min(1, Game.cookies / cost), ready,
			detail: ready ? whyBuy() : why + whenReady(cost), ask: ready && mustAsk(target),
			note: ready && !target.guess && goldenTimes() > 1 ? 'Golden cookies count too, so it pays off sooner than the numbers say.' : ''
		};
	}

	function whenReady(cost) {
		const flow = running ? income : Game.unbuffedCps;
		return flow > 0 ? `Ready in about ${lasting((cost - Game.cookies) / flow)}.` : 'Click the cookie to get going.';
	}

	function whyBuy() {
		if (busy()) return 'Waiting until you close the game’s window.';
		if (!running && settings.buying === 'auto') return 'Buys it once you start.';
		if (target.guess) return `A guess: ${target.guess}.`;
		const soon = `off in ${lasting(target.payback)}.`;
		if (!target.opens) return `Adds ${say(target.gain)} a second. Pays ${soon}`;
		return `${target.more > 1 ? `${target.more} more open` : 'Opens'} ${target.opens.map(name => `“${name}”`).join(' and ')}. Together they pay ${soon}`;
	}

	// ---------------------------------------------------------------- Playing

	let running = false, owed = 0, counted = Date.now();
	let clicks = [], counts = {}, events = [], eventNumber = 0;
	const failures = {}, broken = new Set();

	const away = () => !!(Game.OnAscend || Game.AscendTimer > 0);
	const asleep = () => !!Game.timedout;
	/** Only those words on the game's sleep screen wake it, in whatever language the game speaks. */
	const wake = () => `is asleep. Press “${typeof loc === 'function' ? loc('Click here') : 'Click here'}” in it to wake it up.`;
	const busy = () => !!Game.promptOn;  // the player is answering something
	/** The shimmering veil breaks on a click. The player put it up, so leave it be. */
	const holdingVeil = () => settings.keep_veil && !!has('Shimmering veil') && (!!has('Shimmering veil [off]') || !has('Shimmering veil [on]'));

	/** Tallies are about the real game, so nothing counts while blatant is on. */
	function tally(kind, by = 1) { if (!suite.on) counts[kind] = (counts[kind] || 0) + by; }

	function note(kind, text) {
		const now = new Date(), latest = events[events.length - 1] || {};
		const time = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
		const again = { id: ++eventNumber, time, at: +now, times: latest.times + 1 };
		if (latest.words === text) Object.assign(latest, again, { text: `${text} ×${again.times}` });
		else if (kind === 'bought' && latest.kind === kind && now - latest.at < 5000) {
			Object.assign(latest, again, { words: text, text: `Bought ${again.times} things, last ${text.replace('Bought ', '')}` });
		} else events.push({ ...again, kind, text, words: text, times: 1 });
		if (events.length > 400) events = events.slice(-300);
		hud.happened(kind);
	}

	/** Hidden tabs get slow timers. This runs the frames that are due by the clock and no more.
	 *  It shares the game's own bookkeeping and its five second limit, so no time counts twice.
	 *  After a purchase it doesn't wait as long, because the next one can only be planned once the game has counted it. */
	function keepUp(now) {
		if (!(now - Game.time >= (running && Game.recalculateGains ? GAP : 1500)) || !isFinite(Game.accumulatedDelay)) return;
		const frame = 1000 / Game.fps, due = Math.min(5000, now - Game.time + Game.accumulatedDelay);
		const frames = Math.max(0, Math.floor(due / frame));
		Game.time = now;
		Game.accumulatedDelay = due - frames * frame;
		Game.catchupLogic = 1;
		try {
			for (let i = 1; i <= frames; i++) {
				Game.Logic();
				// A reindeer stays for four seconds, so it could come and go within one long catch-up.
				if (running && i % Math.round(Game.fps) === 0 && !away()) part('catching cookies', catchCookies);
			}
		} finally { Game.catchupLogic = 0; }
	}

	/** Should a new version of the game keep time by itself, stop helping before the game runs fast.
	 *  Catching up after a pause never gains more than five seconds on the clock, so more than that is wrong. */
	const honest = {
		lowest: Infinity, last: 0,
		check(now) {
			const lead = Game.T * 1000 / Game.fps - now;
			if (suite.on || now < this.last || lead < this.lowest) this.lowest = lead;  // the clock itself can be put back too
			this.last = now;
			if (lead - this.lowest < 7000) return;
			broken.add('keeping time');
			note('info', 'Stopped helping the game keep time, it does that itself');
		}
	};

	/** The game forgets the player's latest mouse click when something else is clicked. This puts it back. */
	function besidesPlayer(act) {
		const click = Game.Click;
		act();
		Game.Click = click;
	}

	/** Clicks are owed by the clock and made together when a stall held them up, never more than two seconds' worth. */
	function clickCookie(now) {
		owed = Math.min(2 * settings.rate, owed + Math.max(0, now - counted) * settings.rate / 1000);
		counted = now;
		for (; owed >= 1; owed--) {
			// The game drops clicks less than 20 ms apart. These are as far apart as the pace says, only made late.
			Game.lastClick = Math.min(Game.lastClick, Date.now() - 1000 / settings.rate);
			const before = Game.cookieClicks;
			besidesPlayer(() => Game.ClickCookie(0));
			if (Game.cookieClicks === before) { owed = 0; return; }
			tally('big cookie');
			clicks.push(now);
		}
		if (clicks.length > 250) clicks = clicks.slice(-200);
	}

	const NAMES = { golden: 'golden cookie', reindeer: 'reindeer', wrath: 'wrath cookie' };
	const CAUGHT = ['golden cookie', 'reindeer', 'wrath cookie', 'fortune', 'lump', 'present'];
	const sortOf = event => CAUGHT.includes(event.kind) ? 'caught' : event.kind === 'bought' ? 'bought' : 'notes';
	/** What came of a press just now. Purchases and catches go on all the time, so they are never the answer. */
	const answerSince = number => (events.filter(event => event.id > number && sortOf(event) === 'notes').pop() || {}).words || '';

	const popped = new WeakSet();  // 2.053 would pay twice for the same one
	const LAST_SECONDS = 4;
	let lookedAt = 0;  // in frames of the game

	/** Whether a cookie is still the player's to click, when they asked for the first go.
	 *  In a hidden tab one step can cover several seconds, so what would run out before the next look isn't left. */
	function leftToPlayer(shimmer, step) {
		return settings.golden_first && shimmer.type === 'golden' && shimmer.life > Math.max(LAST_SECONDS * Game.fps, step * 1.5);
	}

	function catchCookies() {
		const step = Math.max(0, Game.T - lookedAt);
		lookedAt = Game.T;
		if (!Game.shimmers.length || holdingVeil()) return;
		const leaveGolden = leavesGolden();
		for (const shimmer of Game.shimmers.slice()) {
			const kind = shimmer.type === 'reindeer' ? 'reindeer' : shimmer.type !== 'golden' ? '' : shimmer.wrath ? 'wrath' : 'golden';
			if (!kind || !settings[kind] || shimmer.popped || popped.has(shimmer) || (leaveGolden && kind !== 'reindeer') || leftToPlayer(shimmer, step)) continue;
			popped.add(shimmer);
			besidesPlayer(() => shimmer.pop());
			if (Game.shimmers.includes(shimmer)) continue;
			tally(NAMES[kind]);
			note(NAMES[kind], `Caught a ${NAMES[kind]}`);
		}
	}

	function catchFortune() {
		if (!settings.fortunes || !Game.TickerEffect || Game.TickerEffect.type !== 'fortune') return;
		if (!Game.tickerL.querySelector('.fortune')) return;  // a narrow window hides it, so a player couldn't see it either
		Game.tickerL.dispatchEvent(new Event('click'));  // only the news ticker hears this
		if (Game.TickerEffect) return;
		tally('fortune');
		note('fortune', 'Caught a fortune in the news');
	}

	/** Only while ripe. Earlier it can fail, and later the game harvests it by itself. */
	function harvestLump() {
		if (!settings.lumps || Game.lumpsTotal < 0 || Game.ascensionMode === 1) return;
		const planted = Game.lumpT, age = Date.now() - planted, before = Game.lumps;
		if (!(age >= Game.lumpRipeAge && age < Game.lumpOverripeAge)) return;
		Game.clickLump();
		if (Game.lumpT === planted) return;
		const gained = Math.max(0, Game.lumps - before);
		tally('lump', gained);
		note('lump', gained === 1 ? 'Harvested a sugar lump' : `Harvested ${gained} sugar lumps`);
	}

	function openPresent() {
		const level = Game.santaLevel, price = Math.pow(level + 1, level + 1);
		if (!settings.presents || settings.buying === 'off' || busy() || !has('A festive hat') || level >= 14 || !suite.keptFirst()) return;
		// A player who wants to be asked still gets presents that cost next to nothing.
		if (Game.cookies <= price + Math.max(reserve(target)[0], settings.buying === 'ask' ? Game.cookies * 0.9 : 0)) return;
		// Every level makes the gifts from earlier ones three times as expensive, so those come first.
		if (settings.buying === 'auto' && advice().some(offer => Game.santaDrops.includes(offer.name))) return;
		// Opening one also opens Santa's panel. Close it again if none was open.
		const closed = Game.specialTab === '';
		if (closed) Game.specialTab = 'santa';
		try { Game.UpgradeSanta(); } finally { if (closed) Game.ToggleSpecialMenu(0); }
		if (Game.santaLevel <= level) return;
		tally('present');
		note('present', `Opened a Santa present for ${say(price)}`);
	}

	/** Write down that something failed. Returns whether it has failed too often: five times with less than a minute in between. */
	function failed(record, what, problem) {
		const now = Date.now();
		record.failures = now - (record.failedAt || 0) > 60000 ? 1 : record.failures + 1;
		record.failedAt = now;
		if (!record.told) complain(what, problem);
		record.told = true;
		return record.failures >= 5;
	}

	/** Run one part. A part that keeps failing, say after a game update, is switched off by itself. */
	function part(name, run) {
		if (broken.has(name)) return;
		try { run(); } catch (problem) {
			failures[name] = failures[name] || {};
			if (!failed(failures[name], name, problem)) return;
			broken.add(name);
			note('info', `Stopped ${name}, it doesn’t work here`);
		}
	}

	const complain = (what, problem) => console.warn(`Cookie Clicker Automation, ${what}:`, problem);

	/** Try something once that might not work here. */
	function attempt(what, run) {
		try { return run(); } catch (problem) { complain(what, problem); return null; }
	}

	let nextLook = 0, turn = 0;

	function tick() {
		if (!alive || !window.Game || !Game.ready) return;
		const now = Date.now();
		if (!asleep()) {
			part('keeping time', () => keepUp(now));
			if (running && settings.big_cookie && !away() && !holdingVeil()) part('clicking', () => clickCookie(now));
			else { owed = 0; counted = now; }
			suite.tick(now);
			if (!away()) part('buying', () => shop(now));
		}
		if (now < nextLook && nextLook - now < 1000) return;
		nextLook = now + 240;
		look(now);
	}

	/** Everything that doesn't have to happen on every click. Four times a second. */
	function look(now) {
		turn++;
		if (Game.mods && Game.mods[PYTHON_MOD]) return stepAside();
		suite.watch();
		if (running && !asleep() && !away()) {
			suite.keptFirst();  // also for a player who does the buying
			part('catching cookies', catchCookies);
			if (turn % 4 === 0) part('reading the news', catchFortune);
			if (turn % 20 === 0) part('harvesting lumps', harvestLump);
			if (turn % 20 === 10) part('opening presents', openPresent);
		}
		part('alerts', () => alerts.check(now));
		part('watching the screen', () => frames.check(now));
		if (turn % 4 === 0) {
			part('counting', () => session.add(now, away() || suite.on ? null : Game.cookiesEarned));
			part('keeping time', () => honest.check(now));
		}
		if (!document.hidden) part('drawing', () => hud.render());
	}

	function setRunning(on) {
		if (running === on) return;
		running = on;
		clicks = [];
		note('info', on ? 'Started' : 'Paused');
		nextPlan = 0;
		suite.apply();
		clock.pace();
		lock.settle();
		hud.sync();
	}

	/** The one way to stop everything at once: a button and a key. */
	function stopEverything() {
		suite.switchOff();
		setRunning(false);
	}

	/** Chrome may freeze a busy hidden tab to save the battery, but not one that holds a lock. */
	const lock = {
		release: null,
		settle() {
			const wanted = alive && (running || suite.on);
			if (wanted === !!this.release || !navigator.locks) return;
			if (!wanted) { this.release(); this.release = null; return; }
			const held = new Promise(done => { this.release = done; });
			navigator.locks.request(STORE, { mode: 'shared' }, () => held).catch(() => {});
		}
	};

	/** Some Linux desktops stop drawing windows on another workspace without telling the page.
	 *  The game would wait for the screen then, so tell it not to draw until frames come again. */
	const frames = {
		asked: 0, request: 0, told: false,
		check(now) {
			if (document.hidden) return this.stop();
			if (this.request) { if (now - this.asked > 1000 && !this.told) { this.told = true; Game.visible = false; } return; }
			this.asked = now;
			this.request = requestAnimationFrame(() => { this.request = 0; this.back(); });
		},
		back() { if (this.told) { this.told = false; Game.visible = document.visibilityState !== 'hidden'; } },
		stop() {
			if (this.request) cancelAnimationFrame(this.request);
			this.request = 0;
			this.back();
		}
	};

	/** A Web Worker keeps time, because browsers slow down the timers of hidden tabs but not a worker's. */
	const clock = {
		worker: null, spare: 0, guard: 0, last: 0,
		/** Milliseconds between ticks: often enough for ten purchases a second and for the suite's parts, on an even beat with the clicks. */
		every() {
			let beat = running ? 100 : 200;
			if (running && settings.big_cookie) for (beat = 1000 / settings.rate; beat > 100; beat /= 2);
			return Math.min(Math.max(document.hidden ? 100 : 20, Math.floor(beat)), suite.on ? 25 : 200);
		},
		start() {
			this.last = Date.now();
			try {
				this.url = URL.createObjectURL(new Blob(['let t;onmessage=e=>{clearInterval(t);t=setInterval(()=>postMessage(0),e.data)}'], { type: 'text/javascript' }));
				this.worker = new Worker(this.url);
				this.worker.onmessage = () => {
					this.last = Date.now();
					if (this.spare) { clearInterval(this.spare); this.spare = 0; }
					tick();
				};
				this.worker.onerror = event => { event.preventDefault(); this.fallBack(); };
			} catch (problem) { this.fallBack(); }
			setTimer(() => this.forgetAddress(), 10000);  // only needed while the worker loads
			this.guard = setInterval(() => { if (Date.now() - this.last > 2500) this.fallBack(); }, 1000);
			document.addEventListener('visibilitychange', this.seen);
			this.pace();
		},
		url: '',
		seen: () => clock.pace(),
		/** Without a worker, plain timers do. They only slow down while the tab is hidden. */
		fallBack() {
			if (!this.spare && alive) this.spare = setInterval(tick, this.every());
		},
		pace() {
			if (this.worker) this.worker.postMessage(this.every());
			if (this.spare) { clearInterval(this.spare); this.spare = setInterval(tick, this.every()); }
		},
		stop() {
			if (this.worker) this.worker.terminate();
			clearInterval(this.spare);
			clearInterval(this.guard);
			document.removeEventListener('visibilitychange', this.seen);
			this.forgetAddress();
			this.worker = null;
		},
		forgetAddress() { if (this.url) URL.revokeObjectURL(this.url); this.url = ''; }
	};

	// ---------------------------------------------------------------- This session

	/** What was baked while playing, for each minute. Ascending, loading a save and blatant mode don't count. */
	const session = {
		seconds: 0, earned: 0, minutes: [], last: null, frames: 0,
		add(now, total) {
			if (Game.T < this.frames) this.last = null;  // the game starts counting its frames again when it loads a save
			this.frames = Game.T;
			const before = this.last;
			this.last = total === null ? null : [now, total];
			if (!before || !this.last) return;
			const seconds = (now - before[0]) / 1000, baked = total - before[1];
			if (baked < 0 || seconds <= 0 || seconds > 150) return;
			const minute = Math.floor(this.seconds / 60);
			if (!this.minutes.length || this.minutes[this.minutes.length - 1].minute !== minute) this.minutes.push({ minute, baked: 0, seconds: 0 });
			const current = this.minutes[this.minutes.length - 1];
			current.baked += baked;
			current.seconds += seconds;
			this.earned += baked;
			this.seconds += seconds;
			if (this.minutes.length > 60) this.minutes.shift();
		},
		get perHour() { return this.seconds ? this.earned / this.seconds * 3600 : 0; },
		/** Cookies a second in each of the last 60 minutes, oldest first. */
		get history() { return this.minutes.filter((m, i) => m.seconds >= 5 || !i).map(m => m.baked / m.seconds); }
	};

	// ---------------------------------------------------------------- Reminders

	const GOLDEN = {
		'Lucky day': 'Golden cookies would show up twice as often.', 'Serendipity': 'Golden cookies would show up twice as often again.',
		'Get lucky': 'Golden cookie effects would last twice as long.'
	};

	const onOffer = name => {
		const me = Game.Upgrades[name];
		return me && me.unlocked && !me.bought && !setAside(me);
	};

	/** Hints about things only the player should decide, most useful first. */
	const HINTS = [
		function christmas() {
			const date = new Date(), day = date.getDate();
			if (Game.season !== 'christmas' || date.getMonth() !== 11 || day < 15 || !onOffer('A festive hat')) return null;
			const left = 31 - day, when = left === 0 ? 'tonight' : left === 1 ? 'tomorrow night' : 'on 31 December';
			return ['christmas-' + date.getFullYear() + (left <= 2 ? '-ending' : ''),
				`Christmas ends ${when}. “A festive hat” costs only a few cookies and starts something new.`];
		},
		function golden() {
			const name = Object.keys(GOLDEN).find(n => onOffer(n) && Game.cookies + BIG_SECONDS * Game.unbuffedCps >= Game.Upgrades[n].getPrice());
			return name ? ['golden-' + name, `“${name}” is within reach. ${GOLDEN[name]}`] : null;
		},
		function ascending() {
			const owned = Math.floor(Game.HowMuchPrestige(Game.cookiesReset));
			const gain = Math.floor(Game.HowMuchPrestige(Game.cookiesReset + Game.cookiesEarned)) - owned, sensible = Math.max(365, owned);
			if (gain < sensible) return null;
			const step = sensible * Math.pow(2, Math.floor(Math.log2(gain / sensible)));
			return [`ascend-${owned}-${step}`, `Ascending now would earn ${say(gain)} prestige levels.`
				+ (owned ? '' : ' You would start over, but bake faster for good.') + ' No rush, it’s your call.'];
		},
		function lumps() {
			const lumps = Game.lumps;
			if (lumps >= 1 && !Object.keys(Game.Objects).some(name => Game.Objects[name].level))
				return ['lumps-first', `You have ${say(lumps)} sugar lump${lumps >= 2 ? 's' : ''}. Spend one on a building’s level button to improve it for good.`];
			const step = [50, 10].find(n => lumps >= n);
			return step ? ['lumps-' + step, `You have ${say(lumps)} sugar lumps saved up, if you’d like to spend some.`] : null;
		},
		function research() {
			return onOffer('Bingo center/Research facility') && Game.cookies >= Game.Upgrades['Bingo center/Research facility'].getPrice()
				? ['research', 'You can afford the research facility. Research makes grandmas stronger and, much later, angry. It’s yours to buy.'] : null;
		},
		function welcome() {
			const key = shortcuts.words('hide');
			return ['welcome', `Hello! Turn the cookie to set the pace, press it to pause. Drag this panel anywhere${key ? `, ${key} hides it` : ''}.`];
		}
	];

	// Hints about these begin with that word. Once the autopilot does it, there is nothing left to decide.
	const HANDLED = { auto_ascend: 'ascend', auto_lumps: 'lumps', auto_research: 'research' };

	function reminder() {
		if (!settings.reminders || away() || suite.on || alerts.warning) return null;
		const handled = Object.keys(HANDLED).filter(id => suite.takesCare(id)).map(id => HANDLED[id]);
		for (const hintFor of HINTS) {
			const found = hintFor();
			if (found && !dismissed.includes(found[0]) && !handled.some(word => found[0].startsWith(word))) return { id: found[0], text: found[1] };
		}
		return null;
	}

	function dismiss(id) {
		if (!dismissed.includes(id)) dismissed.push(id);
		save();
		hud.render();
	}

	// ---------------------------------------------------------------- Alerts

	/** Effects that run at the same time multiply each other. */
	const boost = () => Object.values(Game.buffs).reduce((all, buff) => all * (buff.multCpS || 1) * (buff.multClick || 1), 1);
	const BIG_COMBO = 100;

	/** Whether a golden cookie waits for the player, because nobody else will take it. */
	const goldenWaits = () => (settings.golden_first || !settings.golden || !running || leavesGolden()) && Game.shimmers.some(s => s.type === 'golden' && !s.wrath && !s.popped);

	/** Calls the player once for each golden cookie that waits for them, and once for each big combo.
	 *  Where notifications aren't allowed, the page's title says it instead. */
	const alerts = {
		now: {}, about: '', until: 0, open: null, title: '', audio: null,
		warning: '',  // something the autopilot is about to do, on every page until it is over or the player stops it
		check(now) {
			const calm = suite.on || away(), before = this.now;
			if (this.warning && (!running || away() || now > this.until)) this.quiet();
			this.now = {
				golden: settings.alert_golden && !calm && goldenWaits(),
				combo: settings.alert_combo && !calm && boost() >= BIG_COMBO
			};
			if (this.about && !this.warning && !this.now[this.about] && now > this.until) this.quiet();
			if (!this.warning) {  // that comes first
				if (this.now.golden && !before.golden) this.call('golden', 'A golden cookie is waiting');
				if (this.now.combo && !before.combo) this.call('combo', `Big combo: ×${say(Math.floor(boost()))} right now`);
			}
			if (this.title && !document.title.startsWith(this.title)) document.title = this.title + document.title;
		},
		call(about, text) {
			this.quiet();
			this.about = about;
			this.until = Date.now() + 3000;  // long enough to be seen, even if it's over at once
			note('alert', text);
			if (settings.alert_sound) attempt('the sound', () => this.play(about === 'combo' ? [659, 880, 1319] : [880, 1319]));
			if (!this.allowed || !attempt('the notification', () => this.notify(text))) this.title = `★ ${text}! `;
		},
		/** The autopilot gives notice two minutes ahead. */
		warn(text) {
			this.call('warning', text);
			this.warning = text;
			this.until = Date.now() + 125000;
			hud.warned(text);
		},
		notify(text) {
			this.open = new Notification(text, { body: 'Cookie Clicker', icon: `${Game.resPath || ''}img/goldCookie.png`, tag: STORE, silent: true });
			this.open.onclick = () => { window.focus(); this.quiet(); };
			return true;
		},
		/** A short chime. Browsers only allow it after the player has clicked something on the page. */
		play(notes) {
			const Audio = window.AudioContext || window.webkitAudioContext;
			if (!Audio) return;
			const audio = this.audio = this.audio || new Audio();
			audio.resume().catch(() => {});
			notes.forEach((pitch, i) => {
				const voice = audio.createOscillator(), volume = audio.createGain(), at = audio.currentTime + i * 0.13;
				voice.frequency.value = pitch;
				volume.gain.setValueAtTime(0.0001, at);
				volume.gain.exponentialRampToValueAtTime(0.12, at + 0.02);
				volume.gain.exponentialRampToValueAtTime(0.0001, at + 0.45);
				voice.connect(volume).connect(audio.destination);
				voice.start(at);
				voice.stop(at + 0.5);
			});
			setTimer(() => { if (this.audio) this.audio.suspend().catch(() => {}); }, 2000);  // an idle one still takes some work
		},
		quiet() {
			if (this.open) attempt('the notification', () => this.open.close());
			this.open = null;
			if (this.title && document.title.startsWith(this.title)) document.title = document.title.slice(this.title.length);
			this.title = this.about = '';
			if (this.warning) { this.warning = ''; hud.sync(); }
		},

		get able() { return typeof Notification === 'function' && typeof Notification.requestPermission === 'function'; },
		get allowed() { return this.able && Notification.permission === 'granted'; },
		/** Only asked for when the player switches an alert on. */
		ask() {
			if (!this.able || Notification.permission !== 'default') return;
			attempt('notifications', () => { const answer = Notification.requestPermission(() => hud.sync()); if (answer) answer.then(() => hud.sync(), () => {}); });
		},
		stop() {
			this.quiet();
			if (this.audio) attempt('the sound', () => this.audio.close());
			this.audio = null;
		}
	};

	// ---------------------------------------------------------------- The suite
	// Autopilot, blatant mode, insight and restore points come from the feature files that the Steam mod uses too.
	// This looks after them: it hands out their settings, gives them time, and cleans up behind them.

	/* global makeVault, makeBlatant, makeUnlocks, makeAutopilot, makeMinigames, makeInsight */
	const MAKERS = {
		blatant: () => typeof makeBlatant === 'function' && makeBlatant,
		unlocks: () => typeof makeUnlocks === 'function' && makeUnlocks,
		autopilot: () => typeof makeAutopilot === 'function' && makeAutopilot,
		minigames: () => typeof makeMinigames === 'function' && makeMinigames
	};

	const suite = {
		vault: null, parts: [], insight: null, problem: '',
		on: false,  // blatant mode. Always starts off, and nothing saves it as on.
		real: false,  // on the real save instead of a copy
		held: false,  // Steam achievements are held back
		beatAt: 0, turn: 0, cards: [], cardsAt: 0, saved: [], savedAt: 0,
		tell: news => { if (alive && news && news.text) news.kind === 'alert' ? alerts.warn(String(news.text)) : note(String(news.kind || 'info'), String(news.text)); },

		/** The vault comes first, because Steam hears about achievements as soon as the game loads its save. */
		protect() {
			if (!this.vault && typeof makeVault === 'function') this.vault = attempt('restore points', () => makeVault(this.tell));
			this.releaseSteam();
		},
		/** Whether Steam may have the achievements of a save that was cheated in for real. */
		releaseSteam() {
			if (this.vault && this.vault.releaseSteam) attempt('Steam achievements', () => this.vault.releaseSteam(!settings.hold_steam));
		},

		build() {
			for (const name in MAKERS) {
				const maker = MAKERS[name](), made = maker && attempt(name, () => maker(this.tell, this.vault));
				if (made && Array.isArray(made.catalogue)) this.parts.push(this.adopt(name, made));
			}
			this.insight = typeof makeInsight === 'function' ? attempt('insight', () => makeInsight()) : null;
		},

		/** Anything that doesn't say it is autopilot counts as blatant, which is the careful way round. */
		adopt(name, made) {
			const tier = made.tier === 'autopilot' ? 'autopilot' : 'blatant', start = tier === 'autopilot' ? 'auto_' : 'blatant_';
			const items = made.catalogue.filter(item => item && EXTRA.test(item.id) && item.id.startsWith(start));
			return { name, made, tier, items, presets: Array.isArray(made.presets) ? made.presets : [], going: false, values: '', rest: 0, broken: false };
		},

		/** Call into a part. One that keeps failing is stopped, and the others carry on. */
		run(part, method, ...values) {
			if (part.broken || typeof part.made[method] !== 'function') return undefined;
			try { return part.made[method](...values); } catch (problem) {
				part.rest = Date.now() + 2000;
				if (failed(part, part.name, problem)) this.giveUp(part);
				return undefined;
			}
		},
		giveUp(part) {
			this.halt(part);
			part.broken = true;
			note('info', `Stopped part of the ${part.tier} features, it doesn’t work here`);
		},

		of(tier) { return this.parts.filter(part => part.tier === tier); },
		find(id) { return this.parts.find(part => part.items.some(item => item.id === id)); },
		valueOf(item) { return fits(item, settings.extras[item.id]) ? settings.extras[item.id] : item.default; },
		/** Whether the player chose something else than how it came, which is off or as the game has it. */
		isOn(item) { return item.type !== 'action' && this.valueOf(item) !== item.default; },
		/** Whether the player has handed this decision over. */
		takesCare(id) { const part = this.find(id); return !!part && this.isOn(part.items.find(item => item.id === id)); },
		/** Pausing holds autopilot. Blatant mode has a switch of its own. */
		allowed(part) { return !part.broken && (part.tier === 'autopilot' ? running : this.on); },

		/** Start, change or stop each part, so that it does what the player wants and is allowed to. */
		apply() {
			for (const part of this.parts) {
				if (!this.allowed(part)) { this.halt(part); continue; }
				const values = Object.fromEntries(part.items.filter(item => item.type !== 'action').map(item => [item.id, this.valueOf(item)]));
				const text = JSON.stringify(values);
				if (part.going && part.values === text) continue;
				part.going = true;
				part.values = text;
				this.run(part, 'apply', values);
			}
		},
		halt(part) {
			if (!part.going) return;
			part.going = false;
			attempt(part.name, () => part.made.stop());
		},

		/** Up to 60 times a second. When there is a lot to do, the later parts get their turn next time. */
		tick(now) {
			if (now - this.beatAt < 16 && now >= this.beatAt) return;
			this.beatAt = now;
			const start = performance.now();
			for (let n = 0; n < this.parts.length && performance.now() - start < 8; n++) {
				const part = this.parts[this.turn++ % this.parts.length];
				if (part.going && now >= part.rest) this.run(part, 'tick', now);
			}
		},

		/** A one-off action. Returns whether it was done. */
		act(id, value) {
			const part = this.find(id);
			return !!part && part.going && !asleep() && this.run(part, 'act', id, value) === true;
		},

		/** Why some items can't work right now. */
		reasons() {
			const all = {};
			for (const part of this.parts) {
				const why = part.broken ? 'This stopped working. Start the script again to retry.' : part.tier === 'blatant' && !this.vault ? 'The part that protects your save is missing.' : '';
				if (why) for (const item of part.items) all[item.id] = why;
				else Object.assign(all, this.run(part, 'unavailable') || {});
			}
			return all;
		},

		// Blatant mode

		get sandboxed() { return !!this.vault && attempt('restore points', () => this.vault.sandboxed()) === true; },

		/** Switch blatant on: on a copy of the game, or on the real one after storing a restore point. */
		switchOn(real) {
			if (this.on) this.switchOff();
			const before = eventNumber;
			this.problem = this.whyNot() || this.prepare(real);
			if (this.problem) { this.settle(eventNumber === before ? this.problem : ''); return false; }
			this.on = true;
			this.real = !!real;
			this.settle(real ? 'Blatant is on for your real game' : 'Blatant is on, on a copy of your game');
			return true;
		},
		whyNot() {
			if (!this.vault) return 'Blatant stays off: the part that protects your save is missing.';
			if (this.sandboxed) return 'Blatant stays off: reload the page to get back to your real game first.';
			if (!this.of('blatant').length) return 'This version has nothing blatant in it.';
			return away() ? 'Blatant stays off: finish ascending first.' : asleep() ? `Blatant stays off: the game ${wake()}` : '';
		},
		/** Make sure the real save is safe before anything blatant runs. Returns what went wrong, if anything. */
		prepare(real) {
			const before = eventNumber, done = real ? !!attempt('restore points', () => this.vault.keep('Before playing for real')) : this.exchange(() => this.vault.enter()) && this.sandboxed;
			if (done) return '';
			// When something is in the way, the vault says so itself.
			return eventNumber > before ? `Blatant stays off. ${events[events.length - 1].words}` : `Blatant stays off: ${real ? 'a restore point couldn’t be stored' : 'a copy of your game couldn’t be made'}.`;
		},
		switchOff(why = 'Blatant is off') {
			const wasOn = this.on, undo = this.on && this.real && !this.sandboxed;
			for (const part of this.of('blatant')) this.halt(part);
			this.on = this.real = false;
			if (this.sandboxed) this.exchange(() => this.vault.leave());
			else if (!wasOn) return;
			this.problem = this.sandboxed ? 'The page has to start again to bring your real game back. Nothing was saved over it.'
				: undo ? 'Blatant mode is off. What it changed stays. To undo it, go back to “Before playing for real” under Restore points.' : '';
			this.settle(this.problem || why);
		},
		/** The copy can go away by itself, for one when the player opens another save. */
		watch() {
			if (this.on && !this.real && !this.sandboxed) this.switchOff('Blatant is off, because the copy of your game is gone');
		},

		/** Go over to another save. No part may hold on to the old game meanwhile. */
		exchange(load) {
			this.parts.forEach(part => this.halt(part));
			this.holdSteam(true);  // a save that loads tells Steam about its achievements
			return attempt('restore points', load) === true;
		},

		/** Bring everything in line after a change of game. */
		settle(words) {
			this.holdSteam(this.on && settings.hold_steam);
			lock.settle();
			this.savedAt = 0;
			// Nothing that was planned or counted for the other game may go on in this one.
			session.last = target = null;
			skipped.clear();
			clicks = [];
			owed = 0;
			counted = Date.now();
			told = null;
			replan();
			if (!alive) return;
			this.apply();
			clock.pace();
			if (words) note('info', words);
			hud.sync();
		},
		holdSteam(hold) {
			if (hold === this.held || !this.vault || typeof this.vault.holdSteam !== 'function') return;
			attempt('Steam achievements', () => this.vault.holdSteam(hold));
			this.held = hold;
		},

		// Restore points

		firstPoint: false, since: Date.now(),  // whether the one from before the first start has been seen to
		/** A game worth keeping is stored before anything is spent in it for the first time. Returns whether spending can begin. */
		keptFirst() {
			if (this.firstPoint || !this.vault) return true;
			// It can't be stored while ascending or loading. A minigame that never arrives must not hold things up for ever.
			if (away() || (Date.now() - this.since < 30000 && Object.values(Game.Objects).some(me => me.minigameLoading))) return false;
			this.firstPoint = true;
			if (this.points().length || !(Game.cookiesEarned + Game.cookiesReset > 1e6)) return true;
			const id = attempt('restore points', () => this.vault.keep('Before the first start'));
			this.savedAt = 0;
			if (id) note('vault', 'Stored the restore point “Before the first start”');
			return true;
		},

		/** The stored points, newest first. Reading them takes a while, so not more than needed. */
		points() {
			const now = Date.now();
			if (this.vault && (now - this.savedAt > 10000 || now < this.savedAt)) {
				this.savedAt = now;
				const list = attempt('restore points', () => this.vault.list());
				this.saved = Array.isArray(list) ? list : [];
			}
			return this.saved;
		},
		keep() {
			const before = eventNumber, id = this.vault && attempt('restore points', () => this.vault.keep('Stored by you'));
			this.savedAt = 0;
			if (id || eventNumber === before) note('info', id ? 'Stored a restore point' : 'The restore point couldn’t be stored');
			return !!id;
		},
		restore(id) {
			const before = eventNumber, done = !!this.vault && this.exchange(() => this.vault.restore(id));
			if (done) this.problem = '';
			this.settle(done ? 'Went back to a restore point' : eventNumber === before ? 'That restore point couldn’t be loaded' : '');
			return done;
		},

		/** What insight knows, read once a second at most. */
		read(now) {
			if (!this.insight || (now - this.cardsAt < 950 && now >= this.cardsAt)) return this.cards;
			this.cardsAt = now;
			const cards = attempt('insight', () => this.insight.read());
			if (!Array.isArray(cards)) { this.insight = null; this.cards = []; }
			else this.cards = cards.filter(card => card && card.id && card.label);
			return this.cards;
		},

		/** Take everything out for good. The vault comes last, and goes back to the real game first. Returns false if that
		 *  doesn't work: then the page starts again by itself in a moment, and the save stays locked until it does. */
		stop() {
			this.parts.forEach(part => this.halt(part));
			this.parts = [];
			this.on = this.real = false;
			return !this.vault || attempt('stopping', () => this.vault.stop()) !== false;
		}
	};

	/** Whether a saved value still suits an item. */
	function fits(item, value) {
		if (item.type === 'toggle') return typeof value === 'boolean';
		if (item.type === 'range') return typeof value === 'number' && value >= item.min && value <= item.max;
		return item.type === 'choice' && Array.isArray(item.options) && item.options.some(option => option.value === value);
	}

	// ---------------------------------------------------------------- Keyboard shortcuts

	const RESERVED = /^(Enter|NumpadEnter|Tab|Space|Arrow.*|Home|End|PageUp|PageDown|F5|F11|F12)$/;  // for using the panel, or the browser's own
	const MODIFIER = /^(Shift|Alt|Control|Meta|OS)(Left|Right)?$|^(CapsLock|Fn|AltGraph)$/;
	const SIGNS = {
		Backquote: '`', Minus: '-', Equal: '=', BracketLeft: '[', BracketRight: ']', Semicolon: ';', Quote: '’', Comma: ',', Period: '.', Slash: '/', Backslash: '\\'
	};

	const shortcuts = {
		recording: '',  // which one is being changed
		message: '',
		start() { window.addEventListener('keydown', this.listen, true); },
		stop() { window.removeEventListener('keydown', this.listen, true); },
		listen: event => shortcuts.recording ? shortcuts.record(event) : shortcuts.press(event),

		press(event) {
			if (event.repeat || event.isComposing || event.ctrlKey || event.metaKey || typing(event)) return;
			const combo = combination(event), name = Object.keys(SHORTCUTS).find(key => settings.keys[key].split('|')[0] === combo);
			if (!name) return;
			swallow(event);
			({ hide: () => hud.tuck(), toggle: () => setRunning(!running), panic: stopEverything })[name]();
		},

		/** Take the next key as the new shortcut. */
		record(event) {
			const name = this.recording, code = event.code || '';
			if (MODIFIER.test(code) || !code) return;
			swallow(event);
			if (code === 'Escape') return this.done('');
			if (code === 'Backspace' || code === 'Delete') return this.set(name, '');
			if (event.ctrlKey || event.metaKey) return this.done('Ctrl and Cmd are for the game and your browser. Pick something else.', name);
			if (RESERVED.test(code)) return this.done('That key is needed elsewhere. Pick something else.', name);
			// Letters move around between keyboards, so remember what is printed on the key.
			this.set(name, combination(event) + (/^[a-z]$/i.test(event.key) ? '|' + event.key.toUpperCase() : ''));
		},
		set(name, combo) {
			const taken = combo && Object.keys(SHORTCUTS).find(key => key !== name && settings.keys[key].split('|')[0] === combo.split('|')[0]);
			this.done(taken ? `“${SHORTCUTS[taken][0]}” had that one, so it has none now.` : '');
			change({ keys: { [name]: combo, ...(taken ? { [taken]: '' } : {}) } });
		},
		done(message, name = '') {
			this.message = message;
			this.recording = name;
			hud.sync();
		},

		words(name) {
			const [combo, printed] = settings.keys[name].split('|');
			if (!combo) return '';
			const codes = combo.split('+'), code = codes.pop();
			return [...codes.map(name => ON_MAC && name === 'Alt' ? 'Option' : name), printed || SIGNS[code] || code.replace(/^Key|^Digit/, '').replace(/^Numpad/, 'Numpad ')].join('+');
		}
	};
	const ON_MAC = /Mac|iPhone|iPad/.test(navigator.platform || '');

	const combination = event => (event.altKey ? 'Alt+' : '') + (event.shiftKey ? 'Shift+' : '') + event.code;
	function swallow(event) { event.preventDefault(); event.stopImmediatePropagation(); }

	/** Whether the player is writing something, such as the bakery's name. */
	function typing(event) {
		const el = (event.composedPath && event.composedPath()[0]) || event.target;
		if (!el || !el.tagName) return false;
		if (el.tagName === 'INPUT') return !/^(button|checkbox|radio|range|submit|reset|color|file|image)$/.test(el.type);
		return el.isContentEditable || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT';
	}

	// ---------------------------------------------------------------- Words

	const say = n => typeof Beautify === 'function' ? Beautify(n, n < 1000 ? 1 : 0) : Math.round(n).toLocaleString('en');
	const plain = text => String(text).replace(/<[^>]*>/g, '').replace(/&reg;/g, '®').replace(/&amp;/g, '&');
	const whole = n => (n || 0).toLocaleString('en');

	function lasting(seconds) {
		if (!isFinite(seconds)) return 'a long time';
		// The spaces don't break, so a number stays with its unit.
		if (seconds < 90) return `${Math.max(1, Math.round(seconds))}\u00a0s`;
		if (seconds < 5400) return `${Math.round(seconds / 60)}\u00a0min`;
		if (seconds < 172800) return `${(seconds / 3600).toFixed(1)}\u00a0hours`;
		return seconds < 3e8 ? `${Math.round(seconds / 86400)}\u00a0days` : 'many years';
	}

	/** Time left, exact enough to watch it run down. */
	function countdown(seconds) {
		const s = Math.max(0, Math.ceil(seconds)), two = n => String(n).padStart(2, '0');
		if (s >= 172800) return `${Math.floor(s / 86400)} days`;
		if (s >= 3600) return `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`;
		return `${Math.floor(s / 60)}:${two(s % 60)}`;
	}

	function state() {
		if (!window.Game || !Game.ready) return 'loading';
		if (asleep()) return 'asleep';
		if (away()) return 'ascending';
		if (!running) return 'paused';
		return settings.big_cookie && holdingVeil() ? 'veil' : 'running';
	}

	function realRate() {
		const now = Date.now();
		return clicks.filter(time => now - time < 2000).length / 2;
	}

	// ---------------------------------------------------------------- The panel's look

	// A theme is a tint for the glass and the ink that reads well on it.
	const THEMES = {
		smoke: { name: 'Smoke', tint: [21, 23, 29], floor: 0.30, ink: [255, 255, 255], soft: [226, 229, 236], hot: '#ffc83d', onHot: '#2b1a06', dark: true, shine: 1 },
		clear: { name: 'Clear', tint: [16, 19, 26], floor: 0.12, ink: [255, 255, 255], soft: [234, 236, 242], hot: '#ffc83d', onHot: '#2b1a06', dark: true, shine: 1.15, haze: 0.4 },
		frost: { name: 'Frost', tint: [244, 247, 251], floor: 0.52, ink: [20, 22, 27], soft: [47, 52, 63], hot: '#f0a800', onHot: '#241500', dark: false, shine: 1.2 },
		honey: { name: 'Honey', tint: [74, 38, 6], floor: 0.34, ink: [255, 248, 234], soft: [247, 229, 199], hot: '#ffc83d', onHot: '#2b1a06', dark: true, shine: 1.1 }
	};
	const WHITE = [255, 255, 255], SHADE = [13, 18, 31];
	// Controls are thinner glass laid on the panel: light on dark themes, dark on light ones.
	const FILMS = { well: 0.08, raised: 0.16, track: 0.25, edge: 0.15, bright: 0.32 }, SHEEN = 0.06;

	const luminance = colour => colour.map(v => v / 255).map(v => v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4))
		.reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
	const contrast = (a, b) => (Math.max(luminance(a), luminance(b)) + 0.05) / (Math.min(luminance(a), luminance(b)) + 0.05);
	const over = (colour, amount, under) => under.map((v, i) => v * (1 - amount) + colour[i] * amount);

	/** How bright the game may shine through dark glass, or how dark it may be behind light glass, from 0 to 1,
	 *  so that words keep a contrast of 4.5 to 1 wherever they sit, whatever is behind the panel. */
	function daylight(theme, amount) {
		const film = theme.dark ? WHITE : SHADE;
		// Quiet words sit on a well at most, plain ones on something raised inside a well.
		const places = [[theme.soft, [FILMS.well]], [theme.soft, []], ...(theme.dark ? [[theme.ink, [FILMS.well, FILMS.raised]]] : [])];
		const readable = level => {
			const glass = over(theme.tint, amount, [level * 255, level * 255, level * 255]), lit = theme.dark ? over(WHITE, SHEEN * theme.shine, glass) : glass;
			return places.every(([ink, films]) => contrast(ink, films.reduce((under, strength) => over(film, strength, under), lit)) >= 4.65);
		};
		let good = theme.dark ? 0 : 1, bad = 1 - good;
		if (readable(bad)) return bad;
		for (let i = 0; i < 10; i++) { const middle = (good + bad) / 2; if (readable(middle)) good = middle; else bad = middle; }
		return good;
	}

	/** Brightness behind the glass, as a curve: dark things stay as they are, and the brighter, the more is held back. */
	function curve(theme, level) {
		const room = theme.dark ? level : 1 - level, bend = 1.9;
		const values = Array.from({ length: 17 }, (_, i) => room >= 1 ? i / 16 : room * (1 - Math.exp(-bend * i / 16)) / (1 - Math.exp(-bend)));
		return (theme.dark ? values : values.map(v => 1 - v).reverse()).map(v => v.toFixed(3)).join(' ');
	}

	/** Nearly the same in plain CSS, for browsers that can't use the curve here. The first filter cuts off at full brightness. */
	function tone(theme, level) {
		const room = Math.max(0.05, theme.dark ? level : 1 - level);
		if (room >= 1) return 'brightness(1)';
		const held = `brightness(${Math.min(1.35, 1 / room).toFixed(3)}) brightness(${room.toFixed(3)})`;
		return theme.dark ? held : `invert(1) ${held} invert(1)`;
	}

	const PRESETS = [['cozy', 'Cozy', 5, 'ask'], ['balanced', 'Balanced', 10, 'auto'], ['fast', 'Fast', 40, 'auto']];
	const HEADLINES = { running: 'Baking', paused: 'Paused', ascending: 'Ascending', asleep: 'Asleep', veil: 'Veil is up', loading: 'Starting' };
	const FASTEST = 45, SWEEP = 280;
	// Only Chromium can bend what is behind an element, and it isn't clear since when. Others get plain blur, the old one inside Steam too.
	const CAN_BEND = Number((/Chrom(?:e|ium)\/(\d+)/.exec(navigator.userAgent) || [])[1]) >= 110;

	// The same line drawings as in the desktop panel, on a 20 by 20 grid. The second part is drawn with a thicker pen.
	const ICONS = {
		home: ['M10 2.5a7.5 7.5 0 1 0 7.5 7.5a3.3 3.3 0 0 1-3.7-3.8A3.3 3.3 0 0 1 10 2.5Z', 'M7.3 8.3h.01M10.6 10.9h.01M7.6 12.9h.01M12.6 13.7h.01'],
		suite: ['M5 3.4h2.4A1.6 1.6 0 0 1 9 5v2.4A1.6 1.6 0 0 1 7.4 9H5a1.6 1.6 0 0 1-1.6-1.6V5A1.6 1.6 0 0 1 5 3.4ZM5 11h2.4A1.6 1.6 0 0 1 9 12.6V15a1.6 1.6 0 0 1-1.6 1.6H5A1.6 1.6 0 0 1 3.4 15v-2.4A1.6 1.6 0 0 1 5 11Z'
			+ 'M12.6 11H15a1.6 1.6 0 0 1 1.6 1.6V15a1.6 1.6 0 0 1-1.6 1.6h-2.4A1.6 1.6 0 0 1 11 15v-2.4a1.6 1.6 0 0 1 1.6-1.6ZM13.8 3.2v6M10.8 6.2h6'],
		insight: ['M1.9 10C3.9 6.3 6.7 4.5 10 4.5S16.1 6.3 18.1 10C16.1 13.7 13.3 15.5 10 15.5S3.9 13.7 1.9 10ZM10 7.6a2.4 2.4 0 1 0 0 4.8a2.4 2.4 0 0 0 0-4.8Z'],
		session: ['M10 2.6a7.4 7.4 0 1 0 0 14.8a7.4 7.4 0 0 0 0-14.8ZM10 6v4.2l2.8 1.7'],
		settings: ['M3 6.2h7.1M14.7 6.2H17M12.4 3.9a2.3 2.3 0 1 0 0 4.6a2.3 2.3 0 0 0 0-4.6ZM3 13.8h2.3M9.9 13.8H17M7.6 11.5a2.3 2.3 0 1 0 0 4.6a2.3 2.3 0 0 0 0-4.6Z'],
		shrink: ['M16.4 3.6L12 8M12 4.4V8h3.6M3.6 16.4L8 12M8 15.6V12H4.4'],
		find: ['M8.8 3.4a5.4 5.4 0 1 0 0 10.8a5.4 5.4 0 0 0 0-10.8ZM12.8 12.8l3.8 3.8'],
		back: ['M12.4 4.8L7.2 10l5.2 5.2'],
		open: ['M7.6 4.8L12.8 10l-5.2 5.2'],
		pin: ['M7.4 3h5.2M8.4 3v5L6 11.2h8L11.6 8V3M10 11.2V17'],
		stop: ['M6.8 4.6h6.4a2.2 2.2 0 0 1 2.2 2.2v6.4a2.2 2.2 0 0 1-2.2 2.2H6.8a2.2 2.2 0 0 1-2.2-2.2V6.8a2.2 2.2 0 0 1 2.2-2.2Z'],
		close: ['M5.6 5.6l8.8 8.8M14.4 5.6l-8.8 8.8']
	};

	// Lengths in px grow with the size setting. Those in PX don't.
	const STYLE = `
:host { all: initial; }
* { box-sizing: border-box; margin: 0; }
[hidden] { display: none !important; }
.panel {
	position: fixed; z-index: 100000001; width: 326px; max-width: calc(100vw - 8PX); height: calc(562px + var(--more, 0px)); max-height: calc(var(--room, 100vh) - 8PX);
	display: flex; flex-direction: column; border-radius: 28px; color: var(--ink); color-scheme: var(--scheme);
	touch-action: none; cursor: grab; user-select: none; -webkit-user-select: none;
	font: 500 13px/1.35 "Adwaita Sans", -apple-system, "SF Pro Text", Inter, "Segoe UI", Roboto, system-ui, sans-serif;
	box-shadow: 0 12px 34px -2px rgba(0,0,0,.38), 0 1px 3px rgba(0,0,0,.25);
}
.panel.under { z-index: 40000000; }
.panel.held { cursor: grabbing; }
.panel.compact { width: 290px; height: auto; min-height: 54px; border-radius: 27px; }
.glass, .rim, .aura { position: absolute; inset: 0; border-radius: inherit; pointer-events: none; }
.glass {
	background: linear-gradient(180deg, rgba(255,255,255,calc(${SHEEN} * var(--shine))), rgba(255,255,255,0) 38%), rgba(var(--tint), var(--amount));
	-webkit-backdrop-filter: blur(var(--soften)) saturate(1.8) var(--tone); backdrop-filter: blur(var(--soften)) saturate(1.8) var(--tone);
}
.bend .glass { backdrop-filter: url(#lens) blur(calc(var(--soften) * .5)); }
.solid .glass { background: rgb(var(--tint)); -webkit-backdrop-filter: none; backdrop-filter: none; }
@supports not ((backdrop-filter: blur(1PX)) or (-webkit-backdrop-filter: blur(1PX))) { .glass { background: rgba(var(--tint), .95); } }
.rim { box-shadow: inset 0 0 0 2.5px rgba(0,0,0,.13), inset 0 0 14px rgba(255,255,255,calc(.10 * var(--shine))), inset 0 1PX 1PX rgba(255,255,255,calc(.22 * var(--shine))); }
.rim::after, .aura::after {
	content: ""; position: absolute; inset: 0; border-radius: inherit; padding: 1.5px;
	background: linear-gradient(147deg, rgba(255,255,255,calc(.80 * var(--shine))), rgba(255,255,255,.22) 26%, rgba(255,255,255,.10) 55%, rgba(255,255,255,.20) 78%, rgba(255,255,255,calc(.52 * var(--shine))));
	-webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor;
	mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0);
}
/* Blatant mode: a warm rim that breathes slowly. */
.aura { display: none; box-shadow: 0 0 22px 1px rgba(255,112,40,.62), inset 0 0 18px var(--warm-glow); }
.aura::after { padding: 2.5px; background: linear-gradient(147deg, #ffd27a, #ff7a2e 30%, #ff4d5e 62%, #ffb347); }
.blatant .aura { display: block; animation: breathe 2.8s steps(22) infinite alternate; }
@keyframes breathe { from { opacity: .5; } to { opacity: 1; } }

.scroll { position: relative; flex: 1; min-width: 0; min-height: 0; padding: 18px 18px 14px; overflow: hidden auto; touch-action: pan-y; overscroll-behavior: contain; scrollbar-width: none; border-radius: 28px 28px 0 0; -webkit-mask: var(--fade); mask: var(--fade); --fade: linear-gradient(transparent, #000 12px, #000 calc(100% - 14px), transparent); }
.scroll.moved { --fade: linear-gradient(transparent 44px, #000 58px, #000 calc(100% - 14px), transparent); }
.bannered .scroll, .bannered .scroll.moved { padding-top: 14px; --fade: linear-gradient(transparent, #000 12px, #000 calc(100% - 14px), transparent); }
.scroll::-webkit-scrollbar { display: none; }
.page { display: flex; flex-direction: column; gap: 12px; }
.grip { position: absolute; z-index: 2; left: 50%; top: 0; width: 64px; height: 16px; margin-left: -32px; cursor: inherit; touch-action: none; }
.grip::before { content: ""; position: absolute; left: 14px; right: 14px; top: 6px; height: 4px; border-radius: 2px; background: var(--track); }
.compact > :not(.glass):not(.rim):not(.aura):not(.mini):not(.unseen), .panel:not(.compact) > .mini { display: none; }

button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; text-align: left; }
:focus { outline: none; }
:focus-visible, input:focus-visible + .mark { outline: 2.5px solid var(--ink); outline-offset: 2px; }
h2:focus-visible { outline: none; }
h2 { font-size: 26px; line-height: 1.15; font-weight: 700; letter-spacing: -.01em; }
h3 { font-size: 16px; font-weight: 700; padding: 8px 0 2px; }
b { font-weight: 600; }
.soft { color: var(--quiet); }
.small { font-size: 12px; }
.cut { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.row { display: flex; align-items: center; gap: 6px; }
.apart { justify-content: space-between; }
.fill { flex: 1; min-width: 0; }
.unseen { position: absolute; width: 1PX; height: 1PX; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.icon { display: block; flex: none; width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
.icon .dots { stroke-width: 2.2; }

.pill { min-height: 30px; padding: 4px 13px; border-radius: 15px; background: var(--well); box-shadow: inset 0 0 0 1PX var(--edge); font-weight: 600; white-space: nowrap; transition: transform .11s, background .11s; }
.pill:hover { background: var(--raised); }
.pill:active { transform: scale(.94); }
.pill.strong { background: var(--hot); color: var(--on-hot); box-shadow: none; }
.pill.warm { background: #ff7a2e; color: #2a0f00; box-shadow: none; }
.pill[aria-pressed=true] { background: var(--raised); box-shadow: inset 0 0 0 1.5px var(--ink); }
.pill:disabled { opacity: .45; cursor: default; transform: none; }
.round { display: grid; place-items: center; flex: none; width: 28px; height: 28px; border-radius: 50%; background: var(--well); box-shadow: inset 0 0 0 1PX var(--edge); transition: transform .11s, background .11s; }
.round:hover { background: var(--raised); }
.round:active { transform: scale(.9); }
.round .icon { width: 18px; height: 18px; }
.corner { position: absolute; z-index: 2; top: 13px; right: 13px; display: flex; gap: 6px; }
.round:disabled { opacity: .4; cursor: default; }

.top { display: flex; align-items: center; gap: 14px; }
.top > :last-child { flex: 1; min-width: 0; }
.dial { position: relative; flex: none; width: 136px; height: 136px; border-radius: 50%; background: var(--well); box-shadow: inset 0 0 0 1PX var(--edge); cursor: pointer; touch-action: none; }
.dial svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.dial line { stroke: var(--track); stroke-width: 3; stroke-linecap: round; transition: stroke .15s; }
.dial line.lit { stroke: var(--hot); }
.dial .pointer { stroke: var(--ink); stroke-width: 6; }
.cookie { position: absolute; left: 22px; top: 22px; width: 92px; height: 92px; background: center / contain no-repeat; transition: transform .08s, filter .25s; transform: rotate(var(--turn)); pointer-events: none; }
.dial:hover .cookie { transform: rotate(var(--turn)) scale(1.03); }
.dial:active .cookie { transform: rotate(var(--turn)) scale(.95); }
.idle .cookie { filter: grayscale(.85) brightness(.95); }
.glow { position: absolute; inset: 0; border-radius: 50%; background: var(--hot); opacity: 0; pointer-events: none; }
.glow.on { animation: glow 1s ease-out; }
@keyframes glow { 9% { opacity: .9; } }

.choice { position: relative; display: flex; height: 34px; padding: 3px; border-radius: 17px; background: var(--well); min-width: 0; }
.choice label { position: relative; flex: 1; min-width: 0; cursor: pointer; }
.choice input { position: absolute; inset: 0; opacity: 0; margin: 0; cursor: pointer; }
.choice .mark { position: absolute; inset: 0; border-radius: 14px; display: grid; place-items: center; color: var(--quiet); }
.choice input:checked + .mark { color: var(--ink); font-weight: 600; }
.drop { position: absolute; top: 3px; bottom: 3px; left: 3px; width: calc((100% - 6px) / var(--n)); border-radius: 14px; background: var(--raised); box-shadow: inset 0 0 0 1PX var(--bright), 0 1px 3px rgba(0,0,0,.12); transform: translateX(calc(var(--at) * 100%)); transition: transform .25s cubic-bezier(.3,1.4,.5,1); }

.card { padding: 11px 14px; border-radius: 16px; background: var(--well); display: flex; flex-direction: column; gap: 6px; }
.next .row { font-size: 14px; gap: 8px; }
.next .reason { display: flex; align-items: center; gap: 10px; min-height: 36px; }
.next .bar[hidden] + .reason { min-height: 48px; }
.bar { height: 6px; border-radius: 3px; background: var(--track); overflow: hidden; }
.bar i { display: block; height: 100%; border-radius: inherit; background: var(--hot); min-width: 6px; }
.notice { flex-direction: row; align-items: center; gap: 10px; min-height: 51px; }

.tiles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.tile { position: relative; height: 46px; padding: 6px 4px 6px 34px; border-radius: 14px; box-shadow: inset 0 0 0 1PX var(--edge); font-size: 12px; line-height: 17px; min-width: 0; transition: background .14s; }
.tile:hover { background: var(--well); }
.tile[aria-checked=true] { background: var(--raised); }
.tile[aria-checked=false] .title { color: var(--quiet); }
.tile .tally { font-size: 11px; color: var(--quiet); }
.tile[aria-checked=true] .tally { color: var(--ink); }
.art { position: absolute; left: 5px; top: 10px; width: 26px; height: 26px; opacity: .4; overflow: hidden; background: center / contain no-repeat; }
.tile[aria-checked=true] .art { opacity: 1; }
.art i { display: block; width: 48PX; height: 48PX; transform: scale(calc(26 / 48 * var(--z))); transform-origin: 0 0; }
.news { list-style: none; padding: 0; font-size: 12px; line-height: 17px; min-height: 51px; }
.news li { display: flex; gap: 8px; }
.news .fill { overflow-wrap: anywhere; }

/* Banner, page switch and the question sheet */
.banner { position: relative; flex: none; margin: 20px 80px 0 14px; padding: 9px 10px 10px 14px; border-radius: 18px; background: var(--warm-banner); box-shadow: inset 0 0 0 1PX rgba(255,150,90,.65); }
.banner .row { margin-top: 6px; }
.nav { position: relative; flex: none; display: flex; height: 46px; margin: 0 8px 8px; padding: 3px; border-radius: 23px; background: var(--well); box-shadow: inset 0 0 0 1PX var(--edge); }
.nav .drop { border-radius: 20px; }
.nav button { position: relative; flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; border-radius: 20px; font-size: 10px; line-height: 12px; color: var(--quiet); }
.nav button[aria-current=page] { color: var(--ink); font-weight: 600; }
.nav .dot { position: absolute; top: 4px; left: calc(50% + 9px); width: 8px; height: 8px; border-radius: 50%; background: #ff7a2e; }
.sheet { position: absolute; z-index: 3; inset: 0; border-radius: inherit; display: flex; align-items: flex-end; padding: 10px; background: rgba(var(--tint), .62); cursor: default; animation: appear .16s; }
.ask { width: 100%; padding: 16px; border-radius: 22px; gap: 8px; background: rgb(var(--tint)); box-shadow: inset 0 0 0 1PX var(--bright), 0 8px 30px rgba(0,0,0,.35); max-height: 100%; overflow: auto; }
.ask b { font-size: 16px; line-height: 1.25; }
.ask .row { margin-top: 6px; }
.ask .pill { flex: 1; min-height: 36px; border-radius: 18px; text-align: center; white-space: normal; }
.code { width: 100%; padding: 8px 10px; border: 0; border-radius: 12px; resize: none; font: 11px/1.4 ui-monospace, Menlo, Consolas, monospace; color: var(--ink); background: var(--well); user-select: text; -webkit-user-select: text; }
@keyframes appear { from { opacity: 0; } }

/* Lists of things to switch */
.tight { gap: 6px; }
.toggle { display: flex; align-items: center; justify-content: space-between; gap: 10px; width: 100%; min-height: 32px; border-radius: 10px; }
.switch { flex: none; position: relative; width: 44px; height: 24px; border-radius: 12px; background: var(--track); box-shadow: inset 0 0 0 1PX var(--edge); transition: background .14s; }
.switch::after { content: ""; position: absolute; left: 2px; top: 2px; width: 25px; height: 20px; border-radius: 10px; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.3); transition: transform .2s cubic-bezier(.3,1.4,.5,1); }
[aria-checked=true] > .switch { background: var(--hot); }
[aria-checked=true] > .switch::after { transform: translateX(15px); }
.slide { display: block; padding: 2px 0 4px; }
.slide input { -webkit-appearance: none; appearance: none; display: block; width: 100%; height: 22px; margin: 0; background: none; cursor: pointer; border-radius: 11px; touch-action: none; }
.slide input::-webkit-slider-runnable-track { height: 6px; border-radius: 3px; background: linear-gradient(90deg, var(--hot) var(--fill), var(--track) var(--fill)); }
.slide input::-moz-range-track { height: 6px; border-radius: 3px; background: var(--track); }
.slide input::-moz-range-progress { height: 6px; border-radius: 3px; background: var(--hot); }
.slide input::-webkit-slider-thumb { -webkit-appearance: none; width: 26px; height: 18px; margin-top: -6px; border-radius: 9px; background: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.35); }
.slide input::-moz-range-thumb { width: 26px; height: 18px; border: 0; border-radius: 9px; background: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.35); }
.pick { font: inherit; font-weight: 600; color: var(--ink); height: 30px; max-width: 100%; padding: 0 28px 0 13px; border: 0; border-radius: 15px; -webkit-appearance: none; appearance: none; cursor: pointer; text-overflow: ellipsis;
	background: linear-gradient(45deg, transparent 50%, currentColor 50%) calc(100% - 16px) 13px / 5px 5px no-repeat, linear-gradient(-45deg, transparent 50%, currentColor 50%) calc(100% - 11px) 13px / 5px 5px no-repeat, var(--well); box-shadow: inset 0 0 0 1PX var(--edge); }
.pick option { color: var(--ink); background: rgb(var(--tint)); }
.swatches { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
.swatches label { position: relative; height: 46px; cursor: pointer; }
.swatches input { position: absolute; inset: 0; opacity: 0; margin: 0; cursor: pointer; }
.swatches .mark { position: absolute; inset: 0; border-radius: 14px; box-shadow: inset 0 0 0 1PX var(--bright); font-size: 11px; font-weight: 700; text-align: center; padding-top: 21px; }
.swatches .mark::before { content: ""; position: absolute; left: calc(50% - 14px); top: 10px; width: 28px; height: 5px; border-radius: 3px; background: var(--dot); }
.swatches input:checked + .mark { box-shadow: inset 0 0 0 2px var(--ink); }

.master { gap: 8px; background: var(--warm-card); box-shadow: inset 0 0 0 1.5px rgba(255,140,70,.7); }
.master .toggle b { font-size: 16px; }
.master [aria-checked=true] > .switch { background: #ff7a2e; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chips .pill { white-space: normal; }
.find { position: relative; display: block; }
.find input { width: 100%; height: 34px; padding: 0 12px 0 36px; border: 0; border-radius: 17px; background: var(--well); color: var(--ink); font: inherit; -webkit-appearance: none; appearance: none; user-select: text; -webkit-user-select: text; }
.find input::placeholder { color: var(--quiet); opacity: 1; }
.find .icon { position: absolute; left: 11px; top: 8px; width: 18px; height: 18px; color: var(--quiet); pointer-events: none; }
.group { border-radius: 16px; background: var(--well); }
.fold { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 40px; padding: 8px 14px; border-radius: 16px; font-weight: 600; font-size: 14px; }
.fold .icon { width: 16px; height: 16px; margin-left: -3px; transition: transform .16s; }
.fold[aria-expanded=true] .icon { transform: rotate(90deg); }
.items { padding: 0 14px 6px; }
.item { padding: 8px 0; border-top: 1PX solid var(--edge); }
.item .toggle { min-height: 26px; border-radius: 8px; }
.item .row { gap: 10px; }
.item p { font-size: 12px; line-height: 1.3; margin-top: 2px; }
.item .choice { margin-top: 6px; }
.wraps { flex-wrap: wrap; }
.item.dim .words, .item.dim .switch, .item.dim .slide input, .item.dim .choice, .item.dim .pick { opacity: .6; }
.why { color: var(--quiet); font-style: italic; }

.fact { position: relative; padding: 8px 0; border-top: 1PX solid var(--edge); }
.pins { gap: 0; padding-top: 4px; padding-bottom: 4px; }
.pins > .fact:first-child { border-top: 0; }
/* The label and the value share a line, or take two when they are long. The pin has the corner to itself. */
.phrase { display: flex; flex-wrap: wrap; align-items: baseline; column-gap: 8px; }
.sticky .phrase { padding-right: 24px; }
.said { margin-left: auto; text-align: right; font-variant-numeric: tabular-nums; }
.left { white-space: nowrap; }
.fact .bar { height: 3px; margin: 6px 0 4px; }
.fact .bar i { min-width: 3px; }
.fact[data-tone=good] .bar i { background: var(--good); }
.fact[data-tone=warn] .bar i { background: var(--warn); }
/* Each tone has a shape of its own: a full dot, a ring and a diamond. */
.tone { flex: none; width: 8px; height: 8px; border-radius: 50%; box-shadow: inset 0 0 0 2px var(--hot); align-self: center; }
[data-tone=good] .tone { background: var(--good); box-shadow: none; }
[data-tone=warn] .tone { background: var(--warn); box-shadow: none; border-radius: 1px; transform: rotate(45deg) scale(.9); }
.stick { position: absolute; top: 6px; right: -5px; width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; color: var(--quiet); opacity: .45; }
.stick:hover, .stick:focus-visible, .stick[aria-pressed=true] { opacity: 1; }
.stick[aria-pressed=true] { color: var(--hot); }
.stick .icon { width: 15px; height: 15px; }
.stick[aria-pressed=true] .icon { fill: currentColor; }

.chart { position: relative; height: 128px; padding: 9px 14px; }
.chart .plot { position: absolute; left: 14px; right: 14px; top: 34px; height: 62px; border-bottom: 1PX solid var(--track); }
.chart svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.chart .curve { fill: none; stroke: var(--hot); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
.chart .area { fill: var(--hot); opacity: .16; }
.chart .tip { position: absolute; width: 8px; height: 8px; margin: -4px; border-radius: 50%; background: var(--ink); }
.chart .axis { position: absolute; left: 14px; right: 14px; bottom: 9px; font-size: 11px; }
dl { display: grid; grid-template-columns: 1fr auto; row-gap: 4px; }
dd { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }

.mini { position: relative; display: flex; align-items: center; gap: 10px; padding: 9px; }
.mini > :nth-child(2) { flex: 1; min-width: 0; line-height: 17px; }
.mini .bake { position: relative; flex: none; width: 36px; height: 36px; border-radius: 50%; }
.mini .cookie { left: 0; top: 0; width: 36px; height: 36px; transform: none; }

@media (max-width: 340PX) { .top { gap: 10px; } h2 { font-size: 21px; } .scroll { padding: 16px 13px 12px; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; animation: none !important; } .blatant .aura { opacity: .85; } }
@media (prefers-reduced-transparency: reduce) { .glass { background: rgb(var(--tint)); -webkit-backdrop-filter: none; backdrop-filter: none; } }
@media (prefers-contrast: more) { .glass { background: rgb(var(--tint)); -webkit-backdrop-filter: none; backdrop-filter: none; } .panel { --quiet: var(--ink); border: 1PX solid var(--ink); } }
@media (forced-colors: active) { .panel, .pill, .tile, .switch, .choice, .dial, .card, .group, .nav, .round { border: 1PX solid; } .bar i, .switch::after { background: CanvasText; } input:checked + .mark { text-decoration: underline; } }
`;

	// ---------------------------------------------------------------- The panel

	const DRAWN = ['svg', 'line', 'polyline', 'polygon', 'path'];

	/** Make an element. `on` holds listeners, `text` its words, everything else becomes an attribute. */
	function make(tag, { on = {}, text, ...attributes } = {}, ...children) {
		const el = DRAWN.includes(tag) ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
		for (const key in attributes) if (attributes[key] !== false) el.setAttribute(key, attributes[key] === true ? '' : attributes[key]);
		for (const kind in on) el.addEventListener(kind, on[kind], { passive: false });
		if (text !== undefined) el.textContent = text;
		el.append(...children.filter(Boolean));
		return el;
	}

	// These only touch the page when something changed, which keeps the panel cheap.
	const put = (el, text) => { if (el.textContent !== text) el.textContent = text; };
	const mark = (el, key, value) => { if (el.getAttribute(key) !== String(value)) el.setAttribute(key, value); };
	const show = (el, on) => { if (el.hidden === !!on) el.hidden = !on; };
	const wide = (el, share) => { const width = Math.round(Math.max(0, Math.min(1, share)) * 1000) / 10 + '%'; if (el.style.width !== width) el.style.width = width; };

	const picture = name => `url("${Game.resPath || ''}img/${name}")`;
	const icon = name => make('svg', { viewBox: '0 0 20 20', class: 'icon', 'aria-hidden': 'true' }, ...ICONS[name].map((d, i) => make('path', { d, class: i ? 'dots' : 'line' })));
	const pill = (text, press, extra = '') => make('button', { type: 'button', class: 'pill ' + extra, text, on: { click: press } });
	const round = (name, label, press, extra = '') => make('button', { type: 'button', class: 'round ' + extra, 'aria-label': label, title: label, on: { click: press } }, icon(name));
	const angleFor = rate => -SWEEP / 2 + SWEEP * (rate - 1) / (FASTEST - 1);
	const onSteam = () => typeof App !== 'undefined' && !!App;
	const stays = event => event.stopPropagation();  // keeps a press on a control from dragging the panel

	const hud = {
		host: null, places: {}, sort: 'all', page: 'home', pointsFrom: 'suite', hidden: false, tier: 'autopilot', bound: [], els: {}, lit: -1, spoken: {}, home: null, flashed: 0,

		build() {
			this.host = make(TAG);
			this.keepIn();
			const root = this.root = this.host.attachShadow({ mode: 'open' }), e = this.els;
			e.style = make('style');
			e.lens = make('div', { style: 'position:absolute;width:0;height:0;overflow:hidden', 'aria-hidden': 'true' });
			e.pages = {
				home: this.homePage(), suite: this.suitePage(), points: this.pointsPage(), insight: this.insightPage(),
				session: this.sessionPage(), settings: this.settingsPage()
			};
			for (const name in e.pages) e.pages[name].dataset.page = name;
			e.scroll = make('div', { class: 'scroll', on: { scroll: () => e.scroll.classList.toggle('moved', e.scroll.scrollTop > 6) } }, ...Object.values(e.pages));
			e.live = make('div', { class: 'unseen', role: 'status' });
			e.panel = make('section', { class: 'panel', 'aria-label': 'Cookie Clicker Automation', on: { keydown: event => this.escape(event) } },
				make('div', { class: 'glass' }), make('div', { class: 'rim' }), make('div', { class: 'aura' }),
				make('button', { type: 'button', class: 'grip', 'aria-label': 'Move the panel with the arrow keys', on: { keydown: event => this.nudge(event) } }),
				this.banner(), e.scroll, this.nav(), this.miniBar(), e.live,
				this.corner());
			this.makeDraggable(e.panel);
			root.append(e.style, e.lens, e.panel);
			document.body.append(this.host);
			this.onResize = () => { this.home = null; this.place(); };
			window.addEventListener('resize', this.onResize);
			this.watcher = window.ResizeObserver ? new ResizeObserver(() => { this.place(); this.bend(); }) : null;
			if (this.watcher) this.watcher.observe(e.panel);
			this.sync();
		},

		remove() {
			if (!this.host) return;
			window.removeEventListener('resize', this.onResize);
			if (this.watcher) this.watcher.disconnect();
			this.host.remove();
			this.host = null;
		},

		/** The panel's own clicks and typing stop here instead of reaching the game. */
		keepIn() {
			const own = event => {
				const shortcut = event.ctrlKey || event.metaKey;  // such as Ctrl+S, which saves the game
				const letGo = event.type === 'keyup' && ['Shift', 'Control', 'Alt', 'Meta'].includes(event.key);
				if (!(event.type.startsWith('key') && (shortcut || letGo))) event.stopPropagation();
			};
			for (const kind of ['mousedown', 'click', 'dblclick', 'auxclick', 'contextmenu', 'touchstart', 'touchmove', 'touchend', 'wheel',
				'mousewheel', 'DOMMouseScroll', 'keydown', 'keyup', 'keypress', 'input', 'change', 'copy', 'cut', 'paste']) this.host.addEventListener(kind, own);
		},

		/** Show or hide the whole panel. The game and the clicking carry on. */
		tuck(hidden = !this.hidden) {
			if (!this.host) return;
			this.hidden = hidden;
			this.host.style.display = hidden ? 'none' : '';
			if (!hidden) return this.sync();
			const key = shortcuts.words('hide'), back = key ? `${key} brings it back.` : `To bring it back, type ${GLOBAL}.show() in the browser’s console.`;
			this.inGame(`The panel is hidden. ${back}`);
			console.log(`The Cookie Clicker Automation panel is hidden. ${key ? `Press ${key} or type` : 'Type'} ${GLOBAL}.show() to bring it back.`);
		},
		/** One of the game's own notes, for what can't be said in the panel. */
		inGame(text) { attempt('the note', () => Game.Notify('Cookie Clicker Automation', text, '', 6, 1)); },
		warned(text) {
			if (this.hidden) this.inGame(text); else this.sync();
		},

		// Getting around

		corner() {
			const e = this.els, halt = round('stop', 'Stop everything', stopEverything);
			this.bound.push(() => {
				halt.disabled = !running && !suite.on;
				const key = shortcuts.words('panic');
				mark(halt, 'title', 'Stop everything' + (key ? ` (${key})` : ''));
			});
			return make('div', { class: 'corner' }, halt, round('shrink', 'Shrink', () => { change({ hud_compact: true }); e.grow.focus({ preventScroll: true }); }));
		},

		nav() {
			const e = this.els, drop = make('span', { class: 'drop' });
			e.tabs = {};
			e.nav = make('nav', { class: 'nav', 'aria-label': 'Pages' }, drop);
			const has = { suite: suite.parts.length > 0 || !!suite.vault, insight: !!suite.insight };
			for (const [page, label] of [['home', 'Play'], ['suite', 'Suite'], ['insight', 'Insight'], ['session', 'Session'], ['settings', 'Settings']]) {
				if (has[page] === false) continue;
				e.tabs[page] = make('button', { type: 'button', on: { click: () => this.open(page) } }, icon(page), make('span', { text: label }));
				e.nav.append(e.tabs[page]);
			}
			if (e.tabs.suite) e.tabs.suite.append(e.dot = make('span', { class: 'dot', hidden: true }));
			const names = Object.keys(e.tabs);
			drop.style.setProperty('--n', names.length);
			this.bound.push(() => {
				const at = this.page === 'points' ? this.pointsFrom : this.page;
				drop.style.setProperty('--at', Math.max(0, names.indexOf(at)));
				for (const name of names) name === at ? mark(e.tabs[name], 'aria-current', 'page') : e.tabs[name].removeAttribute('aria-current');
				if (e.dot) show(e.dot, suite.on);
			});
			return e.nav;
		},

		open(page, quiet) {
			const e = this.els, again = page === this.page;
			this.places[this.page] = e.scroll.scrollTop;
			if (page === 'points' && !again) this.pointsFrom = this.page;
			this.page = page;
			for (const name in e.pages) show(e.pages[name], name === page);
			this.bound.forEach(refresh => refresh());
			this.reasonsAt = 0;
			const title = e.pages[page].querySelector('h2[tabindex]');
			if (!quiet && title && this.root.activeElement && this.root.activeElement.matches(':focus-visible')) title.focus({ preventScroll: true });
			this.render();
			e.scroll.scrollTop = again ? 0 : this.places[page] || 0;  // pressing the same tab once more goes to the top
		},

		escape(event) {
			if (event.key !== 'Escape' || settings.hud_compact) return;
			if (this.els.sheet) return this.closeSheet();
			if (this.page === 'home') return;
			const tab = this.els.tabs.home;
			this.open('home', true);
			tab.focus({ preventScroll: true });
		},

		/** A question inside the panel, for anything that is hard to undo. */
		ask({ title, text, yes, warm, extra = [], stay, single }, action) {
			const e = this.els;
			this.closeSheet();
			e.before = this.root.activeElement;
			const no = pill('Cancel', () => this.closeSheet()), go = pill(yes, () => { if (!stay) this.closeSheet(); action(); }, warm ? 'warm' : 'strong');
			e.sheet = make('div', {
				class: 'sheet', role: 'alertdialog', 'aria-modal': 'true', 'aria-labelledby': 'ask-title', 'aria-describedby': 'ask-text',
				on: {
					pointerdown: event => { stays(event); if (event.target === e.sheet) this.closeSheet(); },
					keydown: event => {
						if (event.key !== 'Tab') return;
						event.preventDefault();
						const stops = [...e.sheet.querySelectorAll('textarea, button')], at = stops.indexOf(this.root.activeElement);
						stops[(at + (event.shiftKey ? stops.length - 1 : 1)) % stops.length].focus();
					}
				}
			}, make('div', { class: 'ask card' }, make('b', { id: 'ask-title', text: title }), make('p', { id: 'ask-text', class: 'soft', text }), ...extra, make('div', { class: 'row' }, !single && no, go)));
			e.panel.append(e.sheet);
			for (const el of [e.scroll, e.nav, e.banner]) el.setAttribute('inert', '');
			(single ? go : no).focus({ preventScroll: true });
		},

		closeSheet() {
			const e = this.els;
			if (!e.sheet) return;
			e.sheet.remove();
			e.sheet = null;
			for (const el of [e.scroll, e.nav, e.banner]) el.removeAttribute('inert');
			if (e.before && e.before.isConnected) e.before.focus({ preventScroll: true });
		},

		banner() {
			const e = this.els;
			e.bannerText = make('b');
			e.bannerBack = pill('', () => alerts.warning ? stopEverything() : suite.switchOff(), 'warm');
			e.banner = make('div', { class: 'banner' }, e.bannerText, make('div', { class: 'row' }, e.bannerBack));
			this.bound.push(() => {
				const stuck = !suite.on && suite.sandboxed, wild = suite.on || stuck, soon = alerts.warning;
				show(e.banner, wild || soon);
				e.panel.classList.toggle('blatant', wild);
				e.panel.classList.toggle('bannered', wild || !!soon);
				e.panel.style.setProperty('--more', soon ? 'calc(118PX * var(--z))' : wild ? 'calc(78PX * var(--z))' : '0px');
				put(e.bannerText, soon || (stuck ? 'Still on the copy of your game' : suite.real ? 'Blatant, on your real game' : 'Blatant, on a copy of your game'));
				put(e.bannerBack, soon ? 'Stop' : stuck ? 'Try again' : suite.real ? 'Switch it off' : 'Back to my real game');
				mark(e.bannerText, 'title', suite.sandboxed ? '“Export save” in the game’s options gives you the copy now. Your real save is under Restore points.' : '');
			});
			return e.banner;
		},

		// Home

		homePage() {
			const e = this.els;
			e.dial = this.dial();
			e.headline = make('h2');
			e.pace = make('p');
			e.bank = make('p', { class: 'soft' });
			e.pinned = make('div', { class: 'card pins' });
			e.notice = make('p', { class: 'fill' });
			e.hint = make('div', { class: 'card notice small' }, e.notice, round('close', 'Dismiss', () => { dismiss(e.hint.dataset.id); e.dial.focus({ preventScroll: true }); }));
			e.news = make('ul', { class: 'news', 'aria-label': 'Recent events' });
			return make('div', { class: 'page' },
				make('div', { class: 'top' }, e.dial, make('div', {}, e.headline, e.pace, e.bank)),
				this.choice('Pace and buying', PRESETS.map(p => [p[0], p[1]]),
					() => (PRESETS.find(p => p[2] === Math.round(settings.rate) && ['off', p[3]].includes(settings.buying)) || [])[0],
					value => { const [, , rate, buying] = PRESETS.find(p => p[0] === value); change(settings.buying === 'off' ? { rate } : { rate, buying }); }),
				this.nextCard(),
				make('div', { class: 'tiles', role: 'group', 'aria-label': 'What it catches' },
					this.tile('Golden', 'Golden cookies', 'golden', 'golden cookie', 'goldCookie.png'),
					this.tile('Reindeer', 'Reindeer', 'reindeer', 'reindeer', 'frostedReindeer.png'),
					this.tile('Presents', 'Santa presents', 'presents', 'present', [16, 9]),
					this.tile('Wrath', 'Wrath cookies', 'wrath', 'wrath cookie', 'wrathCookie.png'),
					this.tile('Fortunes', 'Fortunes in the news', 'fortunes', 'fortune', [29, 8]),
					this.tile('Lumps', 'Ripe sugar lumps', 'lumps', 'lump', [29, 14])),
				e.pinned, e.hint, e.news);
		},

		nextCard() {
			const e = this.els;
			e.nextName = make('b', { class: 'cut fill' });
			e.nextPrice = make('span');
			e.fill = make('i');
			e.bar = make('div', { class: 'bar', role: 'progressbar', 'aria-label': 'Saved up', 'aria-valuemin': 0, 'aria-valuemax': 100 }, e.fill);
			e.detail = make('p', { class: 'small soft fill' });
			e.buy = pill('Buy', () => answer(true, e.buy.dataset.name), 'strong');
			e.answers = make('div', { class: 'row' }, pill('Skip', () => answer(false, e.buy.dataset.name)), e.buy);
			return make('div', { class: 'card next' }, make('div', { class: 'row' }, e.nextName, e.nextPrice), e.bar, make('div', { class: 'reason' }, e.detail, e.answers));
		},

		renderHome(now, rate, next, hintNow) {
			const e = this.els, pace = Math.round(settings.rate);
			put(e.headline, HEADLINES[now]);
			put(e.pace, {
				running: settings.big_cookie ? paceWords(pace) : 'Not clicking the big cookie.', paused: 'Press the cookie to start.', ascending: 'It carries on once you’re back.',
				asleep: `The game ${wake()}`, veil: 'It won’t click while the shimmering veil is up.'
			}[now]);
			mark(e.dial, 'aria-valuetext', `${paceWords(pace)}, ${running ? 'running' : 'paused'}`);
			const bank = say(Game.cookies);
			put(e.bank, bank.length > 14 ? bank : `${bank} cookies`);  // a long number says enough on its own
			const lit = Math.round(rate);
			if (lit !== this.lit) { this.lit = lit; e.marks.forEach((line, i) => line.classList.toggle('lit', i < lit)); }
			this.renderNext(next);
			this.tiles.forEach(refresh => refresh());
			this.renderPins();
			// A reminder takes the place of older events.
			show(e.hint, hintNow);
			if (hintNow) { put(e.notice, hintNow.text); e.hint.dataset.id = hintNow.id; }
			show(e.news, settings.hud_events && !hintNow);
			this.listEvents(e.news, 3);
		},

		renderNext(next) {
			const e = this.els, off = settings.buying === 'off';
			put(e.nextName, off ? 'Buying is off' : next ? next.title : 'Nothing to buy yet');
			put(e.nextPrice, next ? next.price : '');
			put(e.detail, off ? 'You choose everything yourself.' : next ? next.detail : 'It looks again every second.');
			mark(e.detail, 'title', next && next.note || '');
			show(e.bar, next && !next.ask);  // the buttons take its place, so the panel doesn't jump
			if (next) { wide(e.fill, next.progress); mark(e.bar, 'aria-valuenow', Math.round(next.progress * 100)); }
			show(e.answers, next && next.ask);
			e.buy.dataset.name = next ? next.name : '';
		},

		listEvents(list, most, sort = 'all') {
			const key = [eventNumber, most, sort].join();
			if (list.dataset.key === key) return;
			list.dataset.key = key;
			list.textContent = '';
			const chosen = events.filter(event => sort === 'all' || sortOf(event) === sort).slice(-most).reverse();
			if (!chosen.length) list.append(make('li', { class: 'soft', text: 'Nothing yet.' }));
			let room = most < 10 ? most : Infinity;
			for (const event of chosen) {
				const line = make('li', {}, make('span', { class: 'fill', text: event.text }), make('span', { class: 'soft', text: event.time }));
				list.append(line);
				if (room === Infinity) continue;
				// A long one takes the room of an older one, so nothing below it moves.
				room -= Math.max(1, Math.round(line.offsetHeight / 17 / settings.hud_scale));
				if (room < 0) { line.remove(); break; }
			}
		},

		// The suite

		suitePage() {
			const e = this.els;
			e.tiers = { autopilot: this.tierPage('autopilot'), blatant: this.tierPage('blatant') };
			e.search = make('input', { type: 'search', placeholder: 'Search', 'aria-label': 'Search the suite', autocomplete: 'off', spellcheck: 'false', on: { pointerdown: stays, input: () => this.sift() } });
			e.whichTier = this.choice('Part of the suite', [['autopilot', 'Autopilot'], ['blatant', 'Blatant']], () => this.tier, value => { this.tier = value; this.sync(); });
			e.foundPoints = suite.vault && make('div', { class: 'card' }, this.pointsRow());
			e.nothing = make('p', { class: 'soft', hidden: true });
			this.bound.push(() => this.sift());
			return make('div', { class: 'page' }, make('h2', { text: 'Suite', tabindex: -1 }),
				suite.parts.length && make('label', { class: 'find' }, icon('find'), e.search), e.whichTier, e.foundPoints, e.nothing,
				e.tiers.autopilot.el, e.tiers.blatant.el);
		},

		/** One list, built entirely from what the parts say they can do. */
		tierPage(tier) {
			const parts = suite.of(tier), groups = [], page = { groups };
			for (const part of parts) for (const item of part.items) {
				let group = groups.find(g => g.name === (item.group || 'Other'));
				if (!group) groups.push(group = { name: item.group || 'Other', rows: [] });
				group.rows.push(this.itemRow(part, item));
			}
			groups.sort((a, b) => (a.name === 'Spending') - (b.name === 'Spending'));  // the rest matters more
			page.about = make('div', { class: 'page' },
				tier === 'blatant' ? this.masterCard() : make('p', { class: 'soft', text: 'Makes choices that are normally yours, using ordinary moves. Everything here starts off.' }),
				!parts.length && make('p', { class: 'soft', text: 'This version has nothing here yet.' }),
				parts.length && this.idleNote(tier),
				tier === 'autopilot' && suite.vault && make('div', { class: 'card' }, this.pointsRow()),
				this.presetChips(parts, tier));
			page.title = make('h3', { text: tier === 'blatant' ? 'Blatant' : 'Autopilot' });
			page.el = make('div', { class: 'page' }, page.about, page.title, make('div', { class: 'page tight' }, ...groups.map((group, i) => this.groupCard(tier, group, i))));
			return page;
		},

		/** The way to the restore points, with how many there are. */
		pointsRow() {
			const count = make('span', { class: 'small soft' });
			(this.counts = this.counts || []).push(count);
			return make('button', { type: 'button', class: 'toggle', on: { click: () => this.open('points') } }, make('span', { text: 'Restore points' }), make('span', { class: 'row' }, count, icon('open')));
		},

		/** Why nothing here is doing anything at the moment. */
		idleNote(tier) {
			const el = make('p', { class: 'small soft', text: tier === 'blatant' ? 'Set things up here first if you like. They start working once blatant mode is on.' : 'Paused. Press the cookie on the Play page to start.' });
			this.bound.push(() => show(el, tier === 'blatant' ? !suite.on : !running));
			return el;
		},

		/** Show only what matches the search, autopilot first. While searching, every group is open. */
		sift() {
			const e = this.els, words = e.search.value.toLowerCase().split(/\s+/).filter(Boolean), searching = words.length > 0;
			let found = 0;
			for (const tier in e.tiers) {
				const page = e.tiers[tier];
				let here = 0;
				for (const group of page.groups) {
					let some = 0;
					for (const row of group.rows) {
						const match = words.every(word => row.words.includes(word) || group.name.toLowerCase().includes(word));
						show(row.el, match);
						some += match;
					}
					show(group.el, some);
					group.unfold(searching);
					here += some;
				}
				show(page.about, !searching);
				show(page.title, searching);
				show(page.el, searching ? here : this.tier === tier);
				found += here;
			}
			const points = searching && suite.vault && words.every(word => 'restore points undo go back backup save'.includes(word));
			if (e.foundPoints) show(e.foundPoints, points);
			show(e.whichTier, !searching);
			show(e.nothing, searching && !found && !points);
			if (searching && !found) put(e.nothing, `Nothing here matches “${e.search.value.trim()}”.`);
		},

		groupCard(tier, group, place) {
			const key = `${tier}/${group.name}`, count = make('span', { class: 'small soft' }), list = make('div', { class: 'items' }, ...group.rows.map(row => row.el));
			const isOpen = () => own(settings.folds, key) ? settings.folds[key] : place === 0;
			const head = make('button', { type: 'button', class: 'fold', on: { click: () => change({ folds: { [key]: !isOpen() } }) } }, icon('open'), make('span', { class: 'cut fill', text: group.name }), count);
			group.unfold = searching => {
				const open = searching || isOpen(), on = group.rows.filter(row => suite.isOn(row.item)).length;
				mark(head, 'aria-expanded', open);
				show(list, open);
				put(count, on ? `${on} on` : '');
			};
			return group.el = make('div', { class: 'group' }, head, list);
		},

		/** Sets of choices at one press, and "All off". Some ask first, because they decide a lot. */
		presetChips(parts, tier) {
			const chips = [], row = make('div', { class: 'chips', role: 'group', 'aria-label': 'Presets' }), items = parts.flatMap(part => part.items).filter(item => item.type !== 'action');
			for (const part of parts) for (const preset of part.presets) {
				const its = preset && preset.values ? items.filter(item => own(preset.values, item.id)) : [];
				if (its.every(item => preset.values[item.id] === item.default)) continue;  // "All off" does that
				const chosen = () => its.every(item => suite.valueOf(item) === preset.values[item.id]), use = () => change({ extras: preset.values });
				const chip = pill(preset.label, () => preset.confirm && !chosen() ? this.ask({ title: preset.label, text: preset.confirm, yes: 'Switch it on', warm: tier === 'blatant' }, use) : use());
				chip.title = preset.help || '';
				chips.push([chip, chosen]);
				row.append(chip);
			}
			const off = pill('All off', () => change({ extras: Object.fromEntries(items.map(item => [item.id, item.default])) })), about = make('p', { class: 'small soft' });
			row.append(off);
			this.bound.push(() => {
				off.disabled = !items.some(item => suite.isOn(item));
				const on = chips.filter(([chip, isOn]) => { const chosen = isOn(); mark(chip, 'aria-pressed', chosen); return chosen; });
				put(about, on.map(([chip]) => chip.title).join(' '));
				show(about, on.length);
			});
			return items.length ? make('div', { class: 'page tight' }, row, about) : null;
		},

		/** One item from a catalogue: its words, its control, and the reason when it can't work. */
		itemRow(part, item) {
			const help = make('p', { class: 'soft', text: item.help || '' }), why = make('p', { class: 'why', hidden: true });
			const row = { item, words: [item.label, item.help].join(' ').toLowerCase(), el: make('div', { class: 'item' }) };
			const kind = { toggle: 'itemToggle', range: 'itemRange', choice: 'itemChoice', action: 'itemAction' }[item.type] || 'itemUnknown';
			row.el.append(...this[kind](part, item, row, why).filter(Boolean), help, why);
			row.explain = reason => {
				if (!reason && Date.now() < (row.saidUntil || 0)) return;  // what came of the last press is still there to read
				row.saidUntil = 0;
				row.el.classList.toggle('dim', !!reason);
				show(why, reason);
				if (reason) put(why, reason);
				if (row.go) row.go.disabled = !!reason || !part.going;
			};
			(this.rows = this.rows || []).push(row);
			return row;
		},
		itemUnknown(part, item) { return [make('span', { class: 'words', text: item.label })]; },
		itemToggle(part, item) {
			const el = make('button', { type: 'button', class: 'toggle', role: 'switch', on: { click: () => change({ extras: { [item.id]: !suite.valueOf(item) } }) } },
				make('span', { class: 'words', text: item.label }), make('span', { class: 'switch' }));
			this.bound.push(() => mark(el, 'aria-checked', suite.valueOf(item)));
			return [el];
		},
		itemRange(part, item) {
			const step = item.step || 1, digits = (String(step).split('.')[1] || '').length, unit = item.unit || '';
			const words = v => /^([×x]|times)$/.test(unit) ? `×${v.toFixed(digits)}` : v.toFixed(digits) + (unit.length === 1 ? unit : unit && ' ' + unit);
			return [this.slider(item.label, item.min, item.max, step, words, () => suite.valueOf(item), value => change({ extras: { [item.id]: value } }))];
		},
		itemChoice(part, item) {
			const options = item.options.map(option => [option.value, option.label]), set = value => change({ extras: { [item.id]: value } });
			const label = make('span', { class: 'words', text: item.label });
			const short = options.length <= 4 && options.every(option => option[1].length <= 40 / options.length);
			if (short) return [label, this.choice(item.label, options, () => suite.valueOf(item), set)];
			return [make('div', { class: 'row apart wraps' }, label, this.picker(item.label, options, () => suite.valueOf(item), set))];
		},
		/** An action can come with a choice or an amount to go with it. */
		itemAction(part, item, row, why) {
			let value = item.default, extra = null;
			if (Array.isArray(item.options)) extra = this.picker(item.label, item.options.map(option => [option.value, option.label]), () => value, chosen => { value = chosen; this.sync(); });
			else if (typeof item.min === 'number' && typeof item.max === 'number') extra = this.slider('', item.min, item.max, item.step || 1, v => `${v}${item.unit ? ' ' + item.unit : ''}`, () => value ?? item.min, chosen => { value = chosen; });
			if (value === undefined && item.options) value = item.options[0].value;
			const act = () => {
				const before = eventNumber, done = suite.act(item.id, value), said = answerSince(before);
				if (!done) row.explain(suite.reasons()[item.id] || said || 'That didn’t work just now.');
				else if (said) { row.saidUntil = Date.now() + 6000; show(why, true); put(why, said); }
				this.reasonsAt = done ? 0 : Date.now() + 2500;
				this.render();
			};
			row.go = pill('Do it', () => item.confirm ? this.ask({ title: item.label, text: item.confirm, yes: 'Do it', warm: part.tier === 'blatant' }, act) : act());
			row.go.setAttribute('aria-label', item.label);
			return [make('div', { class: 'row' }, make('span', { class: 'words fill', text: item.label }), row.go), extra];
		},

		masterCard() {
			const e = this.els;
			e.master = make('button', { type: 'button', class: 'toggle', role: 'switch', on: { click: () => suite.on ? suite.switchOff() : this.goBlatant(settings.blatant_real) } }, make('b', { text: 'Blatant mode' }), make('span', { class: 'switch' }));
			e.where = make('p', { class: 'small soft' });
			e.problem = make('p', { class: 'small', role: 'alert' });
			const steam = onSteam() && this.toggle('Hold back Steam achievements', 'hold_steam');
			this.bound.push(() => {
				mark(e.master, 'aria-checked', suite.on);
				put(e.where, suite.sandboxed ? 'You’re on a copy, and “Export save” in the game’s options gives you that copy. Your real save is under Restore points, “Show my save as text”.'
					: settings.blatant_real ? 'Plays on your real save and changes it for good. A restore point is stored first.'
					: 'Plays on a copy. Switch it off and your real game comes back as if you had just opened it.');
				show(e.problem, suite.problem);
				put(e.problem, suite.problem);
			});
			return make('div', { class: 'card master' }, e.master,
				make('p', { class: 'soft', text: 'Open cheating in your own game: speed, free things, unlocks. It always starts off.' }),
				this.choice('Where to play', [['copy', 'On a copy'], ['real', 'For real']], () => settings.blatant_real ? 'real' : 'copy', value => this.playOn(value === 'real')),
				e.where, e.problem, steam,
				this.pointsRow());
		},

		goBlatant(real) {
			if (!real) return suite.switchOn(false);
			this.ask({ title: 'Go blatant on your real game?', text: this.consequences(), yes: 'Play for real', warm: true }, () => suite.switchOn(true));
		},
		consequences() {
			return 'This changes your real game. A restore point is stored first.' + (!onSteam() ? '' : settings.hold_steam
				? ' Once you use a cheat, the save is marked and Steam gets no more achievements from it, not even fair ones. Without the in-game part, here or on another computer, Steam gets them all.'
				: ' Steam gets every achievement you win this way, and can’t take them back.');
		},
		/** Choose the copy or the real game. While blatant is on this moves over at once. */
		playOn(real) {
			if (!suite.on) return change({ blatant_real: real });
			this.bound.forEach(refresh => refresh());  // stay on the old choice until the player confirms
			if (!real) { change({ blatant_real: false }); return suite.switchOn(false); }
			this.ask({ title: 'Go blatant on your real game?', text: `The copy is dropped. ${this.consequences()}`, yes: 'Play for real', warm: true },
				() => { change({ blatant_real: true }); suite.switchOn(true); });
		},

		renderSuite(now) {
			if (now < (this.reasonsAt || 0)) return;
			this.reasonsAt = now + 1000;
			const reasons = suite.reasons();
			for (const row of this.rows || []) row.explain(reasons[row.item.id]);
			const points = suite.points().length;
			for (const count of this.counts || []) put(count, points ? String(points) : 'None yet');
		},

		// Restore points

		pointsPage() {
			const e = this.els;
			e.points = make('div', { class: 'page tight' });
			e.keep = pill('Store a restore point', () => { suite.keep(); this.render(); }, 'strong');
			return make('div', { class: 'page' },
				make('div', { class: 'row' }, round('back', 'Back', () => this.open(this.pointsFrom)), make('h2', { text: 'Restore points', tabindex: -1 })),
				make('p', { class: 'soft', text: 'Copies of your save, kept in this browser. Going back to one stores what you have now first.' }),
				make('div', { class: 'row' }, e.keep, pill('Show my save as text', () => this.showSave())), e.points);
		},

		renderPoints() {
			const e = this.els, points = suite.points(), copy = suite.sandboxed, key = JSON.stringify([points.map(p => p.id), copy]);
			if (e.points.dataset.key === key) return;
			e.points.dataset.key = key;
			e.points.textContent = '';
			if (!points.length) e.points.append(make('p', { class: 'soft', text: 'There are none yet.' }));
			else if (copy) e.points.append(make('p', { class: 'why', text: 'You’re on a copy now, so going back only changes the copy.' }));
			for (const point of points) e.points.append(this.pointCard(point));
		},
		pointCard(point) {
			const when = whenWords(point.time), cookies = typeof point.cookies === 'number' ? say(point.cookies) : String(point.cookies ?? '');
			const back = pill('Go back', () => this.ask({
				title: `Go back to ${when}?`, text: `“${point.label}”${cookies ? `, with ${cookies} cookies in the bank` : ''}. What you have now is stored first.`, yes: 'Go back'
			}, () => { suite.restore(point.id); this.sync(); }));
			return make('div', { class: 'card notice' }, make('div', { class: 'fill' }, make('b', { text: point.label }), make('p', { class: 'small soft', text: when + (cookies ? `, ${cookies} cookies` : '') })), back);
		},

		// Insight

		insightPage() {
			const e = this.els;
			e.facts = make('div', { class: 'page tight' });
			e.noFacts = make('p', { class: 'soft', text: 'Nothing to report yet.' });
			this.factRows = new Map();
			this.factGroups = [];
			return make('div', { class: 'page' }, make('h2', { text: 'Insight', tabindex: -1 }), e.noFacts, e.facts);
		},

		renderInsight(now) {
			const e = this.els, cards = suite.read(now), key = cards.map(card => card.group + '/' + card.id).join();
			show(e.noFacts, !cards.length);
			if (this.factKey !== key) {
				this.factKey = key;
				this.steady(() => this.layFacts(cards));
			}
			for (const card of cards) this.factRows.get(card.id).fill(card, now);
			this.factGroups.forEach(group => group.unfold());
		},

		/** Put the facts in the order they come in. Rows that stay are used again. */
		layFacts(cards) {
			const rows = new Map(), groups = new Map();
			for (const card of cards) {
				const row = this.factRows.get(card.id) || this.factRow(card, true), name = card.group || 'Now';
				rows.set(card.id, row);
				if (!groups.has(name)) groups.set(name, []);
				groups.get(name).push(row);
			}
			this.factRows = rows;
			this.factGroups = [...groups].map(([name, members]) => this.factGroup(name, members));
			this.els.facts.textContent = '';
			this.els.facts.append(...this.factGroups.map(group => group.el));
		},

		factGroup(name, rows) {
			const known = this.knownGroups = this.knownGroups || {}, key = `insight/${name}`, count = make('span', { class: 'small soft', text: String(rows.length) });
			if (!own(known, name)) known[name] = Object.values(known).filter(Boolean).length < 3;  // the first few are open until the player says otherwise
			const isOpen = () => own(settings.folds, key) ? settings.folds[key] : known[name];
			const list = make('div', { class: 'items' }, ...rows.map(row => row.el));
			const head = make('button', { type: 'button', class: 'fold', 'data-keep': key, on: { click: () => change({ folds: { [key]: !isOpen() } }) } }, icon('open'), make('span', { class: 'cut fill', text: name }), count);
			return { el: make('div', { class: 'group' }, head, list), unfold: () => { mark(head, 'aria-expanded', isOpen()); show(list, isOpen()); } };
		},

		/** Change a list without moving what the player is looking at, or taking the keyboard's place away. */
		steady(rebuild) {
			const e = this.els, held = this.root.activeElement && this.root.activeElement.dataset.keep, top = e.scroll.getBoundingClientRect().top;
			const anchor = e.scroll.scrollTop > 6 && [...e.facts.querySelectorAll('.fact, .fold')].find(el => el.getClientRects().length && el.getBoundingClientRect().bottom > top + 50);
			const name = anchor && (anchor.dataset.keep || anchor.dataset.fact), before = anchor && anchor.getBoundingClientRect().top;
			rebuild();
			this.factGroups.forEach(group => group.unfold());
			const same = name && [...e.facts.querySelectorAll('.fact, .fold')].find(el => (el.dataset.keep || el.dataset.fact) === name);
			if (same && same.getClientRects().length) e.scroll.scrollTop += same.getBoundingClientRect().top - before;
			const control = held && [...e.facts.querySelectorAll('[data-keep]')].find(el => el.dataset.keep === held);
			if (control) control.focus({ preventScroll: true });
		},

		/** One thing worth knowing. The value and the time left read as one phrase. */
		factRow(card, stickable) {
			const label = make('span', { class: 'soft' }), value = make('b'), left = make('span', { class: 'left' }), help = make('p', { class: 'small soft' });
			const thin = make('i'), bar = make('div', { class: 'bar', 'aria-hidden': 'true' }, thin), tone = make('span', { class: 'tone', 'aria-hidden': 'true' });
			const stick = stickable && make('button', { type: 'button', class: 'stick', 'data-keep': 'pin ' + card.id, title: 'Show on the Play page', on: { click: () => this.stick(card.id) } }, icon('pin'));
			const el = make('div', { class: 'fact' + (stickable ? ' sticky' : ''), 'data-fact': card.id }, make('div', { class: 'phrase' }, tone, label, make('span', { class: 'said' }, value, ' ', left)), stick, bar, help);
			return {
				el,
				fill: (now, at) => {
					put(label, now.label);
					put(value, String(now.value ?? ''));
					put(left, typeof now.until === 'number' ? countdown(now.until - (at - suite.cardsAt) / 1000) : '');
					put(help, stickable ? now.help || '' : '');
					show(help, help.textContent);
					show(bar, typeof now.progress === 'number');
					if (typeof now.progress === 'number') wide(thin, now.progress);
					mark(el, 'data-tone', now.tone || 'none');
					show(tone, now.tone);
					if (!stick) return;
					mark(stick, 'aria-label', `Show ${now.label} on the Play page`);
					mark(stick, 'aria-pressed', settings.pins.includes(card.id));
				}
			};
		},

		stick(id) {
			const pins = settings.pins.includes(id) ? settings.pins.filter(pin => pin !== id) : [...settings.pins, id].slice(-3);
			change({ pins });
		},

		/** Up to three facts of the player's choice on the home page. */
		renderPins() {
			const e = this.els;
			show(e.pinned, settings.pins.length && suite.insight);
			if (e.pinned.hidden) return;
			const now = Date.now(), cards = suite.read(now), chosen = settings.pins.map(id => cards.find(card => card.id === id)).filter(Boolean), key = chosen.map(card => card.id).join();
			if (this.pinKey !== key) {
				this.pinKey = key;
				this.pinRows = chosen.map(card => this.factRow(card, false));
				e.pinned.textContent = '';
				e.pinned.append(...this.pinRows.map(row => row.el));
			}
			show(e.pinned, chosen.length);
			chosen.forEach((card, i) => this.pinRows[i].fill(card, now));
		},

		// This session

		sessionPage() {
			const e = this.els;
			e.span = make('span');
			e.latest = make('b');
			e.area = make('path', { class: 'area' });
			e.curve = make('path', { class: 'curve' });
			e.tip = make('span', { class: 'tip' });
			e.noCurve = make('p', { class: 'small soft', text: 'The line appears after a few minutes of play.' });
			e.since = make('span');
			e.chart = make('div', { class: 'card chart', role: 'img' },
				make('div', { class: 'row apart' }, make('span', { class: 'small soft', text: 'Cookies per second' }), e.latest),
				make('div', { class: 'plot' }, make('svg', { viewBox: '0 0 254 62', preserveAspectRatio: 'none' }, e.area, e.curve), e.tip, e.noCurve),
				e.axis = make('div', { class: 'axis row apart soft' }, e.since, make('span', { text: 'Now' })));
			e.sums = {};
			const list = make('dl');
			for (const [key, label] of [['earned', 'Cookies made'], ['hour', 'Made per hour'], ['big cookie', 'Clicks on the big cookie'], ['bought', 'Things bought']]) {
				list.append(make('dt', { class: 'soft', text: label }), e.sums[key] = make('dd'));
			}
			e.allNews = make('ul', { class: 'news', 'aria-label': 'Recent events' });
			e.notCounted = make('p', { class: 'why', text: 'Blatant mode isn’t counted here.' });
			return make('div', { class: 'page' }, make('h2', { text: 'This session', tabindex: -1 }), make('p', { class: 'soft' }, e.span), e.notCounted, e.chart, list,
				this.choice('Show', [['all', 'All'], ['caught', 'Caught'], ['bought', 'Bought'], ['notes', 'Notes']], () => this.sort, value => { this.sort = value; this.sync(); }), e.allNews);
		},

		renderSession() {
			const e = this.els, minutes = Math.floor(session.seconds / 60), history = session.history, enough = history.length > 2;
			put(e.span, minutes < 1 ? 'Just started' : minutes < 60 ? `${minutes} min of play` : `${Math.floor(minutes / 60)} h ${minutes % 60} min of play`);
			show(e.notCounted, suite.on);
			put(e.latest, say(Game.cookiesPs));
			const sums = { earned: say(session.earned), hour: say(Math.floor(session.perHour)) };
			for (const key in e.sums) put(e.sums[key], sums[key] || whole(counts[key]));
			this.listEvents(e.allNews, 60, this.sort);
			for (const el of [e.area, e.curve]) el.style.display = enough ? '' : 'none';
			show(e.tip, enough);
			show(e.axis, enough);
			show(e.noCurve, !enough);
			mark(e.chart, 'aria-label', `Cookies per second, now ${say(Game.cookiesPs)}`);
			if (!enough) return;
			const points = spread(history, 254, 62), line = smooth(points), end = points[points.length - 1];
			mark(e.curve, 'd', line);
			mark(e.area, 'd', `${line} L ${end[0]} 62 L 0 62 Z`);
			e.tip.style.left = '100%';
			e.tip.style.top = end[1] / 62 * 100 + '%';
			put(e.since, `${history.length} min ago`);
		},

		// Settings

		settingsPage() {
			const e = this.els;
			this.part = 'play';
			e.sections = { play: this.playSettings(), look: this.lookSettings(), keys: this.keySettings() };
			this.bound.push(() => { for (const name in e.sections) show(e.sections[name], name === this.part); });
			return make('div', { class: 'page' }, make('h2', { text: 'Settings', tabindex: -1 }),
				this.choice('Settings for', [['play', 'Playing'], ['look', 'Look'], ['keys', 'Keys']], () => this.part, value => { this.part = value; this.sync(); }),
				e.sections.play, e.sections.look, e.sections.keys);
		},

		playSettings() {
			const whenBuying = make('div', { class: 'page tight' },
				this.toggle('Buildings', 'buy_buildings'), this.toggle('Upgrades', 'buy_upgrades'), this.toggle('Ask before big buys', 'ask_big'),
				this.toggle('Save up for Lucky cookies', 'lucky_bank'),
				this.slide('Always keep', 'reserve_minutes', 5, v => v === 0 ? 'nothing' : `${v} min of income`));
			this.bound.push(() => show(whenBuying, settings.buying !== 'off'));
			return make('div', { class: 'page tight' },
				make('h3', { text: 'Clicking' }),
				this.toggle('Click the big cookie', 'big_cookie'), ...this.firstGo(), this.toggle('Leave the shimmering veil up', 'keep_veil'), this.toggle('Start paused', 'start_paused'),
				make('h3', { text: 'Buying' }),
				this.choice('Buying', [['off', 'Off'], ['ask', 'Ask me'], ['auto', 'Automatic']], () => settings.buying, value => change({ buying: value })),
				whenBuying,
				make('h3', { text: 'Alerts' }),
				this.toggle('Tell me when a decision waits', 'reminders'),
				...this.alertSettings(),
				suite.vault && make('h3', { text: 'Your save' }),
				suite.vault && make('div', { class: 'row' }, pill('Restore points', () => this.open('points'))),
				make('h3', { text: 'These settings' }),
				make('div', { class: 'chips' },
					pill('Copy or paste', () => this.share()),
					pill('Reset all', () => this.ask({ title: 'Reset all settings?', text: 'Every setting goes back to how it came, the suite’s too. Your game isn’t touched.', yes: 'Reset' }, resetAll)),
					pill('Stop and remove', () => this.ask({ title: 'Stop and take the panel out?', text: 'Your settings and restore points stay in this browser. Your game carries on without it.', yes: 'Stop' }, () => stop()))));
		},

		alertSettings() {
			const sound = this.toggle('With a short sound', 'alert_sound'), how = make('p', { class: 'small soft' });
			const tryIt = make('div', { class: 'row' }, pill('Try it', () => { alerts.call('golden', 'This is how it calls you'); }));
			this.bound.push(() => {
				const on = settings.alert_golden || settings.alert_combo;
				for (const el of [sound, how, tryIt]) show(el, on);
				put(how, (settings.alert_golden && settings.golden && !settings.golden_first ? 'Golden cookies are caught for you, so none waits. “Give me the first go” or a pause changes that. ' : '')
					+ (alerts.allowed ? 'It uses your browser’s notifications.' : 'Without your browser’s notifications, the page’s title and this panel tell you.'));
			});
			return [this.toggle('Tell me about golden cookies', 'alert_golden'), this.toggle('Tell me about big combos', 'alert_combo'), sound, how, tryIt];
		},

		firstGo() {
			const first = make('p', { class: 'small soft', text: 'Golden and wrath cookies wait for you, and it takes the ones you leave in their last four seconds.' });
			this.bound.push(() => show(first, settings.golden_first));
			return [this.toggle('Give me the first go', 'golden_first'), first];
		},

		lookSettings() {
			const percent = v => Math.round(v * 100) + '%';
			const seeThrough = make('div', { class: 'page tight' }, this.slide('Tint', 'hud_tint', 0.05, percent), this.slide('Blur', 'hud_blur', 0.05, percent),
				CAN_BEND && this.toggle('Bend the game behind the glass', 'hud_lens'));
			this.bound.push(() => show(seeThrough, !settings.hud_solid));
			return make('div', { class: 'page tight' },
				make('h3', { text: 'Glass' }), this.swatches(),
				this.toggle('Solid, nothing shines through', 'hud_solid'), seeThrough,
				make('h3', { text: 'Panel' }),
				this.slide('Size', 'hud_scale', 0.05, percent, true),
				this.toggle('Show recent events', 'hud_events'), this.toggle('Flash for golden cookies', 'hud_flash'),
				make('div', { class: 'row', style: 'padding-top:6PX' }, pill('Put the panel back', () => { this.home = null; change({ hud_x: -1, hud_y: -1 }); })));
		},

		/** A field with text to take along, and the button that copies it. */
		textToCopy(name, value, fixed) {
			const text = make('textarea', { class: 'code', rows: 5, 'aria-label': name, spellcheck: 'false', readonly: !!fixed });
			text.value = value;
			const copy = pill('Copy', () => {
				text.focus();
				text.select();
				const copied = () => put(copy, 'Copied');
				if (document.execCommand('copy')) copied();
				else if (navigator.clipboard) navigator.clipboard.writeText(text.value).then(copied, () => {});
			});
			return [text, make('div', { class: 'row' }, copy)];
		},

		/** The save as text, for keeping it outside of this browser. On a copy that is the real one, which stays where the game keeps it. */
		showSave() {
			const copy = suite.sandboxed, due = Game.toSave, save = copy ? localStorage.getItem(Game.SaveTo) || '' : Game.WriteSave(1);
			Game.toSave = due;  // asking for the text makes the game forget a save that is due
			this.ask({
				title: copy ? 'Your real save as text' : 'Your save as text', yes: 'Done', single: true, extra: this.textToCopy('Your save as text', save, true),
				text: `${copy ? 'This is your real game, not the copy you are playing on. ' : ''}Copy this and keep it somewhere safe. In the game, Options and then Import save takes it back.`
			}, () => {});
		},

		/** The settings as text, to keep or to bring to another browser. */
		share() {
			const [text, copy] = this.textToCopy('Settings as text', JSON.stringify({ ...settings, hud_x: undefined, hud_y: undefined }));
			const wrong = make('p', { class: 'small', role: 'alert' });
			this.ask({ title: 'Settings as text', text: 'Copy this to keep it, or paste one here and press Use.', yes: 'Use', extra: [text, copy, wrong], stay: true }, () => {
				let values = null;
				try { values = JSON.parse(text.value); } catch (problem) { /* told below */ }
				if (!values || typeof values !== 'object' || !Object.keys(values).some(key => own(settings, key))) { put(wrong, 'That isn’t a text from here.'); return; }
				if (values.extras) settings.extras = {};  // these are the other browser's choices, not some of both
				change(values);
				this.closeSheet();
				note('info', 'Took over other settings');
			});
			text.focus();
			text.select();
		},

		keySettings() {
			const e = this.els;
			e.keyNote = make('p', { class: 'small soft', role: 'status' });
			const rows = Object.keys(SHORTCUTS).map(name => {
				const key = pill('', () => { key.focus(); shortcuts.done('', shortcuts.recording === name ? '' : name); });
				key.addEventListener('blur', () => { if (shortcuts.recording === name) shortcuts.done(''); });
				const off = round('close', `Remove the shortcut for ${SHORTCUTS[name][0].toLowerCase()}`, () => shortcuts.set(name, ''));
				this.bound.push(() => {
					const words = shortcuts.words(name), waiting = shortcuts.recording === name;
					put(key, waiting ? 'Press a key' : words || 'None');
					mark(key, 'aria-label', `${SHORTCUTS[name][0]}: ${words || 'no shortcut'}. Change it`);
					mark(key, 'aria-pressed', waiting);
					off.disabled = !words;
					off.style.visibility = words ? '' : 'hidden';
				});
				return make('div', { class: 'row', style: 'min-height:38PX' }, make('span', { class: 'fill', text: SHORTCUTS[name][0] }), key, off);
			});
			this.bound.push(() => put(e.keyNote, shortcuts.message || (shortcuts.recording ? `Esc keeps the old one, ${ON_MAC ? 'Delete' : 'Backspace'} removes it.` : 'Press a shortcut here to change it. They rest while you type.')));
			return make('div', { class: 'page tight' }, make('h3', { text: 'Keyboard' }), ...rows, e.keyNote);
		},

		// The compact bar

		miniBar() {
			const e = this.els;
			e.bake = make('button', { type: 'button', class: 'bake', on: { click: () => setRunning(!running) } }, make('span', { class: 'cookie', style: `background-image:${picture('perfectCookie.png')}` }));
			e.miniTop = make('div', { class: 'cut', style: 'font-weight:600' });
			e.miniLow = make('div', { class: 'cut small soft' });
			e.grow = pill('Open', () => { if (alerts.warning) return stopEverything(); change({ hud_compact: false }); this.els.tabs[this.page === 'points' ? this.pointsFrom : this.page].focus({ preventScroll: true }); });
			return make('div', { class: 'mini' }, e.bake, make('div', {}, e.miniTop, e.miniLow), e.grow);
		},

		renderMini(now, rate, next, hintNow) {
			const e = this.els;
			mark(e.bake, 'aria-label', running ? 'Pause' : 'Start');
			e.miniLow.classList.toggle('cut', !alerts.warning);
			put(e.grow, alerts.warning ? 'Stop' : 'Open');
			if (alerts.warning) { put(e.miniTop, 'Wait a moment'); put(e.miniLow, alerts.warning); return; }
			put(e.miniTop, now === 'running' && settings.big_cookie ? paceWords(Math.round(rate)) : HEADLINES[now]);
			put(e.miniLow, suite.on ? suite.real ? 'Blatant, on your real game' : 'Blatant, on a copy' : hintNow && hintNow.id !== 'welcome' ? hintNow.text
				: settings.buying === 'off' || !next ? `${say(Game.cookies)} cookies` : `${next.ask ? 'Ready to buy' : 'Next'}: ${next.title}`);
		},

		// Controls

		/** The cookie is the control: turn it to set the pace, press it to start or pause. */
		dial() {
			const ticks = make('svg', { viewBox: '0 0 136 136', 'aria-hidden': 'true' });
			for (let i = 1; i <= FASTEST; i++) ticks.append(make('line', { x1: 68, x2: 68, y1: 6.5, y2: 12.5, transform: `rotate(${angleFor(i)} 68 68)` }));
			const pointer = make('line', { class: 'pointer', x1: 68, x2: 68, y1: 4, y2: 15 });
			ticks.append(pointer);
			this.els.marks = [...ticks.querySelectorAll('line:not(.pointer)')];
			const glow = this.els.glow = make('div', { class: 'glow', on: { animationend: () => glow.classList.remove('on') } });
			const dial = make('div', {
				class: 'dial', role: 'slider', tabindex: 0, 'aria-label': 'Clicks a second', 'aria-valuemin': 1, 'aria-valuemax': FASTEST,
				'aria-description': 'Press Enter or Space to start or pause', on: this.dialMoves(() => dial)
			}, ticks, make('div', { class: 'cookie', style: `background-image:${picture('perfectCookie.png')}` }), glow);
			this.bound.push(() => {
				const pace = Math.round(settings.rate);
				dial.style.setProperty('--turn', angleFor(pace) + 'deg');
				mark(pointer, 'transform', `rotate(${angleFor(pace)} 68 68)`);
				mark(dial, 'aria-valuenow', pace);
			});
			return dial;
		},

		dialMoves(dial) {
			const turnTo = pace => change({ rate: Math.max(1, Math.min(FASTEST, Math.round(pace))) });
			const paceAt = event => {
				const box = dial().getBoundingClientRect();
				const angle = Math.atan2(event.clientX - box.left - box.width / 2, box.top + box.height / 2 - event.clientY) * 180 / Math.PI;
				return Math.round(1 + (Math.max(-SWEEP / 2, Math.min(SWEEP / 2, angle)) + SWEEP / 2) / SWEEP * (FASTEST - 1));
			};
			let start = null, moved = false;
			return {
				keydown: event => {
					const step = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 5, PageDown: -5 }[event.key];
					if (step) turnTo(settings.rate + step);
					else if (event.key === 'Home') turnTo(1);
					else if (event.key === 'End') turnTo(FASTEST);
					else if (event.key === ' ' || event.key === 'Enter') { if (!event.repeat) setRunning(!running); }
					else return;
					event.preventDefault();
				},
				pointerdown: event => {
					stays(event);
					if (event.button) return;
					start = [event.clientX, event.clientY];
					moved = false;
					dial().setPointerCapture(event.pointerId);
				},
				pointermove: event => {
					if (!start || (!moved && Math.hypot(event.clientX - start[0], event.clientY - start[1]) < 6)) return;
					moved = true;
					if (paceAt(event) !== settings.rate) turnTo(paceAt(event));
				},
				pointerup: () => { if (start && !moved) setRunning(!running); start = null; },
				pointercancel: () => { start = null; },
				wheel: event => { event.preventDefault(); turnTo(settings.rate + (event.deltaY < 0 ? 1 : -1)); }
			};
		},

		choice(label, options, value, choose) {
			const group = 'choice-' + this.bound.length, inputs = [], drop = make('span', { class: 'drop' });
			const el = make('div', { class: 'choice', role: 'radiogroup', 'aria-label': label, style: `--n:${options.length}` }, drop);
			for (const [key, text] of options) {
				const input = make('input', { type: 'radio', name: group, on: { change: () => choose(key), pointerdown: stays } });
				inputs.push(input);
				el.append(make('label', {}, input, make('span', { class: 'mark cut', text })));
			}
			this.bound.push(() => {
				const at = options.findIndex(option => option[0] === value());
				inputs.forEach((input, i) => { input.checked = i === at; });
				show(drop, at >= 0);
				drop.style.setProperty('--at', Math.max(0, at));
			});
			return el;
		},

		picker(label, options, value, choose) {
			const el = make('select', { class: 'pick', 'aria-label': label, on: { pointerdown: stays, change: () => choose(options[el.selectedIndex][0]) } }, ...options.map(option => make('option', { text: option[1] })));
			this.bound.push(() => { el.selectedIndex = Math.max(0, options.findIndex(option => option[0] === value())); });
			return el;
		},

		/** A slider. A late one waits until it is let go, for settings that would move it away from the pointer. */
		slider(text, min, max, step, words, value, choose, late) {
			const said = make('span', { class: 'soft' });
			const tell = now => {
				put(said, words(now));
				mark(input, 'aria-valuetext', words(now));
				input.style.setProperty('--fill', `calc((13PX + ${(now - min) / (max - min || 1)} * (100% / var(--z) - 26PX)) * var(--z))`);
			};
			const store = () => choose(Number(input.value));
			const input = make('input', {
				type: 'range', min, max, step, 'aria-label': text || 'Amount',
				on: { pointerdown: stays, input: () => { tell(Number(input.value)); if (!late) store(); }, change: store }
			});
			this.bound.push(() => { input.value = value(); tell(Number(input.value)); });
			return make('label', { class: 'slide' }, make('span', { class: 'row apart' }, make('span', { class: 'words', text }), said), input);
		},
		slide(text, setting, step, words, late) {
			return this.slider(text, ...RANGES[setting], step, words, () => settings[setting], value => change({ [setting]: value }), late);
		},

		toggle(text, setting) {
			const flip = () => { change({ [setting]: !settings[setting] }); if (settings[setting] && setting.startsWith('alert_')) alerts.ask(); };
			const el = make('button', { type: 'button', class: 'toggle', role: 'switch', on: { click: flip } }, make('span', { text }), make('span', { class: 'switch' }));
			this.bound.push(() => mark(el, 'aria-checked', settings[setting]));
			return el;
		},

		tile(text, full, setting, kind, art) {
			const amount = make('div', { class: 'tally cut' }), image = make('span', { class: 'art' });
			if (Array.isArray(art)) image.append(make('i', { style: `background:${picture('icons.png?v=' + Game.version)} ${-art[0] * 48}px ${-art[1] * 48}px` }));
			else image.style.backgroundImage = picture(art);
			const el = make('button', { type: 'button', class: 'tile', role: 'switch', 'aria-label': full, title: full, on: { click: () => change({ [setting]: !settings[setting] }) } }, image, make('div', { class: 'title cut', text }), amount);
			(this.tiles = this.tiles || []).push(() => {
				mark(el, 'aria-checked', settings[setting]);
				// Presents cost cookies, so they stay closed while buying is off.
				put(amount, !settings[setting] ? 'Off' : setting === 'presents' && settings.buying === 'off' ? 'Not now' : counts[kind] ? whole(counts[kind]) : 'On');
			});
			return el;
		},

		swatches() {
			const inputs = {}, el = make('div', { class: 'swatches', role: 'radiogroup', 'aria-label': 'Glass' });
			for (const key in THEMES) {
				const theme = THEMES[key];
				inputs[key] = make('input', { type: 'radio', name: 'glass', on: { change: () => change({ hud_theme: key }), pointerdown: stays } });
				el.append(make('label', {}, inputs[key], make('span', { class: 'mark', text: theme.name, style: `background:rgba(${theme.tint},${Math.min(0.92, theme.floor + 0.55)});color:rgb(${theme.ink});--dot:${theme.hot}` })));
			}
			this.bound.push(() => { for (const key in inputs) inputs[key].checked = key === settings.hud_theme; });
			return el;
		},

		// Look and place

		/** Show the settings as they are now. */
		sync() {
			if (!this.host) return;
			const e = this.els, theme = THEMES[settings.hud_theme], film = strength => `rgba(${theme.dark ? WHITE : SHADE},${strength})`;
			const amount = theme.floor + (0.94 - theme.floor) * settings.hud_tint;
			this.level = daylight(theme, amount);
			const look = {
				z: settings.hud_scale, ink: `rgb(${theme.ink})`, quiet: `rgb(${theme.soft})`, hot: theme.hot, 'on-hot': theme.onHot, tint: theme.tint, shine: theme.shine, scheme: theme.dark ? 'dark' : 'light',
				amount, tone: tone(theme, this.level), soften: (4 + 16 * settings.hud_blur) * (theme.haze || 1) + 'px',
				...Object.fromEntries(Object.keys(FILMS).map(name => [name, film(FILMS[name])])), ...(theme.dark ? {} : { raised: 'rgba(255,255,255,.66)' }),
				'warm-glow': theme.dark ? 'rgba(255,112,40,.42)' : 'rgba(255,190,140,.42)',
				'warm-card': theme.dark ? 'rgba(255,112,40,.16)' : 'rgba(255,196,160,.38)', 'warm-banner': theme.dark ? 'rgba(255,112,40,.24)' : 'rgba(255,184,140,.5)',
				good: theme.dark ? '#7fdc8f' : '#1f8f45', warn: theme.dark ? '#ff8f6b' : '#c8390b', room: window.innerHeight + 'px'
			};
			for (const key in look) e.panel.style.setProperty('--' + key, look[key]);
			if (!e.style.textContent) e.style.textContent = STYLE.replace(/(-?\d*\.?\d+)px/g, 'calc($1PX * var(--z))');
			e.panel.classList.toggle('solid', settings.hud_solid);
			e.panel.classList.toggle('compact', settings.hud_compact);
			if (settings.hud_compact) this.closeSheet();
			for (const name in e.pages) show(e.pages[name], name === this.page);
			this.reasonsAt = 0;
			this.bound.forEach(refresh => refresh());
			this.bend();
			this.place();
			this.render();
		},

		/** A map for the lens: near the rim it shifts what is behind the glass, in the middle it doesn't. */
		bend() {
			if (!this.host) return;
			const e = this.els, on = CAN_BEND && settings.hud_lens && !settings.hud_solid, w = e.panel.offsetWidth, h = e.panel.offsetHeight;
			const table = curve(THEMES[settings.hud_theme], this.level);
			const key = on ? [w, h, settings.hud_scale, settings.hud_compact, table].join() : '';
			if (key === this.bent) return;
			this.bent = key;
			e.panel.classList.toggle('bend', on && w > 0);
			if (!on || !w) { e.lens.textContent = ''; return; }
			const corner = (settings.hud_compact ? 27 : 28) * settings.hud_scale, rim = Math.min(20 * settings.hud_scale, h / 4);
			const map = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><defs>`
				+ '<linearGradient id="x" x1="1" x2="0" y1="0" y2="0"><stop stop-color="#000"/><stop offset="1" stop-color="#f00"/></linearGradient>'
				+ '<linearGradient id="y" x1="0" x2="0" y1="1" y2="0"><stop stop-color="#000"/><stop offset="1" stop-color="#00f"/></linearGradient></defs>'
				+ `<rect width="${w}" height="${h}" fill="#000"/><rect width="${w}" height="${h}" fill="url(#x)"/><rect width="${w}" height="${h}" fill="url(#y)" style="mix-blend-mode:screen"/>`
				+ `<rect x="${rim}" y="${rim}" width="${w - 2 * rim}" height="${h - 2 * rim}" rx="${Math.max(4, corner - rim / 2)}" fill="#800080" style="filter:blur(${rim / 2}px)"/></svg>`;
			e.lens.innerHTML = `<svg width="0" height="0"><filter id="lens" filterUnits="userSpaceOnUse" x="0" y="0" width="${w}" height="${h}" color-interpolation-filters="sRGB">`
				+ `<feImage href="data:image/svg+xml,${encodeURIComponent(map)}" x="0" y="0" width="${w}" height="${h}" result="map"/>`
				+ `<feDisplacementMap in="SourceGraphic" in2="map" scale="${44 * settings.hud_scale}" xChannelSelector="R" yChannelSelector="B"/><feColorMatrix type="saturate" values="1.8"/>`
				+ `<feComponentTransfer>${['R', 'G', 'B'].map(c => `<feFunc${c} type="table" tableValues="${table}"/>`).join('')}</feComponentTransfer></filter></svg>`;
		},

		/** Until it is moved, the panel sits under the big cookie, or beside the store if there's no room. */
		findHome(w, h) {
			const box = id => { const el = document.getElementById(id); return el ? el.getBoundingClientRect() : { left: 0, right: 0, top: 0, bottom: 0, width: 0 }; };
			const under = box('bigCookie').bottom + 44, left = box('sectionLeft'), middle = box('sectionMiddle');
			if (left.width >= w + 12 && window.innerHeight - under > h) return [10, under];
			if (middle.width >= w + 40) return [middle.right - w - 28, box('comments').bottom + 12];
			return [8, window.innerHeight - h - 8];
		},

		place(at) {
			if (!this.host || this.hidden) return;
			const panel = this.els.panel;
			panel.style.setProperty('--room', window.innerHeight + 'px');
			const w = panel.offsetWidth, h = panel.offsetHeight;
			if (!at && settings.hud_x < 0) this.home = this.home || this.findHome(w, h);
			const [x, y] = at || (settings.hud_x < 0 ? this.home : [settings.hud_x, settings.hud_y]);
			const keepIn = (value, size, room) => Math.round(Math.max(4, Math.min(room - size - 4, value)));
			this.at = [keepIn(x, w, window.innerWidth), keepIn(y, h, window.innerHeight)];
			panel.style.left = this.at[0] + 'px';
			panel.style.top = this.at[1] + 'px';
		},

		makeDraggable(panel) {
			let grip = null, moved = false;
			const drop = () => {
				if (grip && moved) change({ hud_x: this.at[0], hud_y: this.at[1] });
				grip = null;
				panel.classList.remove('held');
			};
			panel.addEventListener('pointerdown', event => {
				if (event.button || event.target.closest('button:not(.grip), input, label, select, textarea')) return;
				grip = [event.clientX - this.at[0], event.clientY - this.at[1]];
				moved = false;
				panel.setPointerCapture(event.pointerId);  // a quick pull leaves the panel behind
			});
			panel.addEventListener('pointermove', event => {
				if (!grip) return;
				const to = [event.clientX - grip[0], event.clientY - grip[1]];
				if (!moved && Math.hypot(to[0] - this.at[0], to[1] - this.at[1]) < 4) return;
				if (!moved) { moved = true; panel.classList.add('held'); }
				this.place(to);
			});
			panel.addEventListener('pointerup', drop);
			panel.addEventListener('pointercancel', drop);
		},

		nudge(event) {
			const step = { ArrowLeft: [-16, 0], ArrowRight: [16, 0], ArrowUp: [0, -16], ArrowDown: [0, 16] }[event.key];
			if (!step) return;
			event.preventDefault();
			this.place([this.at[0] + step[0], this.at[1] + step[1]]);
			change({ hud_x: this.at[0], hud_y: this.at[1] });
		},

		// News

		/** A soft flash for a catch, never more than one in two seconds. */
		happened(kind) {
			const now = Date.now();
			if (!this.host || this.hidden || document.hidden || !settings.hud_flash || now - this.flashed < 2000 || !['golden cookie', 'reindeer', 'fortune', 'alert'].includes(kind)) return;
			this.flashed = now;
			this.els.glow.classList.add('on');
		},

		/** Tell screen readers about the few things that matter, each when it changes. */
		speak(news) {
			for (const about in news) {
				if (news[about] === this.spoken[about]) continue;
				this.spoken[about] = news[about];
				if (news[about]) put(this.els.live, news[about]);
			}
		},

		render() {
			if (!this.host || this.hidden || !window.Game || !Game.ready) return;
			const e = this.els, now = state(), rate = realRate(), next = nextUp(), hintNow = reminder(), time = Date.now();
			e.panel.classList.toggle('idle', now !== 'running');
			// Above the game's notes, but under its questions and the darkness around them.
			e.panel.classList.toggle('under', busy() || Game.choiceSelectorOn > -1);
			this.speak({
				warning: alerts.warning, hint: hintNow ? hintNow.text : '', state: HEADLINES[now], ask: next && next.ask ? `${next.title} is ready to buy for ${next.price}.` : '',
				blatant: suite.on ? e.bannerText.textContent : ''
			});
			if (settings.hud_compact) this.renderMini(now, rate, next, hintNow);
			else if (this.page === 'home') this.renderHome(now, rate, next, hintNow);
			else if (this.page === 'suite') this.renderSuite(time);
			else if (this.page === 'points') this.renderPoints();
			else if (this.page === 'insight') this.renderInsight(time);
			else if (this.page === 'session') this.renderSession();
		}
	};

	const paceWords = n => `${n} ${n === 1 ? 'click' : 'clicks'} a second`;

	function whenWords(time) {
		const date = new Date(time);
		if (isNaN(date)) return String(time);
		const clockTime = date.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
		return date.toDateString() === new Date().toDateString() ? `today at ${clockTime}` : `${date.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })} at ${clockTime}`;
	}

	/** Points for a line that starts at zero, spread over some room. */
	function spread(values, width, height) {
		const top = Math.max(...values, 1e-9);
		return values.map((value, i) => [i * width / (values.length - 1), 4 + (height - 4) * (1 - Math.max(0, value) / top)]);
	}

	/** Curves through every point without ever swinging past one. */
	function smooth(points) {
		const slopes = points.slice(1).map((p, i) => (p[1] - points[i][1]) / (p[0] - points[i][0]));
		const bends = points.map((p, i) => {
			const a = slopes[i - 1] ?? slopes[0], b = slopes[i] ?? slopes[slopes.length - 1];
			return a * b <= 0 ? 0 : 2 * a * b / (a + b);
		});
		const at = (x, y) => `${x.toFixed(1)} ${y.toFixed(1)}`;
		return points.slice(1).reduce((path, p, i) => {
			const from = points[i], third = (p[0] - from[0]) / 3;
			return `${path} C ${at(from[0] + third, from[1] + bends[i] * third)} ${at(p[0] - third, p[1] - bends[i + 1] * third)} ${at(...p)}`;
		}, `M ${at(...points[0])}`);
	}

	// ---------------------------------------------------------------- Starting and stopping

	let alive = true, waiting = 0;
	const timers = new Set();

	function setTimer(run, after) {
		const timer = setTimeout(() => { timers.delete(timer); if (alive) run(); }, after);
		timers.add(timer);
	}

	/** Take everything out of the page. Settings stay in this browser unless `forget` is true. Restore points and the
	 *  times of cheating always stay, because they protect saves that are still around.
	 *  Returns false if the page has to start again first, to bring the real game back. */
	function stop(forget, quiet) {
		if (forget === true) attempt('forgetting', () => localStorage.removeItem(STORE));  // also works after it has stopped
		if (!alive) return true;
		alive = running = false;
		clearInterval(waiting);
		timers.forEach(clearTimeout);
		for (const thing of [clock, frames, alerts, shortcuts]) attempt('stopping', () => thing.stop());
		if (window[GLOBAL] === handle) delete window[GLOBAL];
		if (!suite.stop()) { console.log('The page starts again in a moment, to bring your real game back.'); return false; }
		attempt('stopping', () => lock.settle());
		attempt('stopping', () => hud.remove());
		if (quiet !== true) console.log('Cookie Clicker Automation has stopped' + (forget === true
			? ' and forgotten its settings. Restore points and the times of cheating, if there are any, stay in this browser.' : '. Its settings and your restore points stay in this browser.'));
		return true;
	}

	function stepAside() {
		stop(false, true);
		console.log('Cookie Clicker Automation stepped aside, because the Python version’s mod is active in this game.');
	}

	/** What you can type in the console. */
	const handle = {
		version: VERSION,
		start() { setRunning(true); },
		pause() { setRunning(false); },
		show() { hud.tuck(false); },
		hide() { hud.tuck(true); },
		stop() { return stop(); },
		/** Stop and delete the settings. Restore points and the times of cheating stay. */
		forget() { return stop(true); },
		/** Change settings: set('rate', 20) or set({ rate: 20, buying: 'ask' }). */
		set(key, value) { return change(typeof key === 'object' ? key : { [key]: value }).length > 0; },
		/** The best purchases right now, best first. With `opens`, gain and payback count everything it takes to open those upgrades. */
		advice() { return advice().map(({ kind, name, price, gain, payback, guess, opens }) => ({ kind, name, price, gain, payback, guess: !!guess, opens: opens || [] })); },
		/** Everything autopilot and blatant mode have to offer. */
		catalogue() { return suite.parts.flatMap(part => part.items.map(item => ({ ...item, tier: part.tier, value: suite.valueOf(item) }))); },
		/** Do one of the suite's actions, as listed by catalogue(). */
		act(id, value) { return suite.act(id, value); },
		/** Blatant mode on a copy of your game, on or off. Playing for real is only offered in the panel, which asks first. */
		blatant(on) { if (on) return suite.switchOn(false); suite.switchOff(); return !suite.on; },
		/** The same as the stop button in the panel. */
		stopEverything() { stopEverything(); },
		status() {
			return {
				state: state(), running, rate: realRate(), counts: { ...counts }, events: events.slice(-30).map(({ id, time, kind, text }) => ({ id, time, kind, text })), next: nextUp(), reminder: reminder(), page: hud.page,
				worker: !!clock.worker && !clock.spare, session: { seconds: session.seconds, earned: session.earned, perHour: session.perHour, history: session.history },
				suite: { blatant: suite.on, real: suite.real, sandbox: suite.sandboxed, steam_held: suite.held, unavailable: suite.reasons(), vault: suite.points(), problem: suite.problem },
				settings: JSON.parse(JSON.stringify(settings))
			};
		}
	};

	/** On Steam the save arrives a moment after the mods have started. Until then the game looks brand new. */
	function whenLoaded(run) {
		if (!onSteam() || Game.loopT) return run();
		const seed = Game.seed, latest = Date.now() + 10000;
		waiting = setInterval(() => {
			if (Game.seed === seed && Date.now() < latest) return;
			clearInterval(waiting);
			run();
		}, 100);
	}

	function begin() {
		if (Game.mods && Game.mods[PYTHON_MOD]) return stepAside();
		suite.protect();
		whenLoaded(open);
	}

	function open() {
		suite.build();
		hud.build();
		shortcuts.start();
		clock.start();
		if (!settings.start_paused) setRunning(true);
		hud.render();
		console.log(`Cookie Clicker Automation ${VERSION} is on. To stop it: ${GLOBAL}.stop()`);
	}

	function launch() {
		const earlier = window[GLOBAL];
		if (earlier && typeof earlier.stop === 'function' && attempt('replacing the earlier copy', () => earlier.stop()) === false) return;
		window[GLOBAL] = handle;
		load();
		if (window.Game && Game.ready) return begin();
		let tries = 0;
		waiting = setInterval(() => {
			if (window.Game && Game.ready) { clearInterval(waiting); begin(); }
			else if (!window.Game && HOST === 'console' && ++tries > 20) { stop(false, true); console.log('Cookie Clicker isn’t on this page. Open the game first, then try again.'); }
		}, 500);
	}

	if (HOST === 'steam') {
		// The game reads its save and talks to Steam soon after this file has loaded, so the vault has to be there by then.
		load();
		suite.protect();
		Game.registerMod('cookie clicker automation v1 stand alone', { init: launch });
	} else launch();
})();
