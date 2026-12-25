function makeBlatant(tell, vault) {
	// Open cheating, one item each, all off at first. Actions change the save itself, so only the copy or a restore
	// point takes them back. Everything else is held in place while it is on, and stop() puts back what was there.
	// Checked against 2.053 and 2.058. The Steam game runs on Chromium 87, so nothing newer than that is used here.

	const LIMIT = 1e250;  // far below what the game can count, so that sums never reach Infinity
	const MOST_BUILDINGS = 4000;  // beyond about 5000 the game's prices are Infinity
	const MOST_COOKIES = 40;  // golden cookies on the screen at once

	// ---- What is on offer

	const item = (type, id, label, help, more) => Object.assign({ id: 'blatant_' + id, label: label, help: help, type: type }, more);
	const action = (id, label, help) => item('action', id, label, help);
	const toggle = (id, label, help) => item('toggle', id, label, help, { default: false });
	const range = (id, label, help, min, max, step, unit, first) => item('range', id, label, help, { min, max, step, unit, default: first });
	const choice = (id, label, help, options, first) => item('choice', id, label, help, {
		default: first, options: options.map(([value, label]) => ({ value, label }))
	});
	const times = [[1, 'Normal'], [2, '2 times'], [10, '10 times'], [100, '100 times'], [1000, '1,000 times'], [1e6, '1 million times']];

	// [label, the game's name for it, its strength in the game]. The longer names are the game's own.
	const EFFECTS = {
		frenzy: ['Frenzy', 'frenzy', () => [7]],
		elder: ['Elder frenzy', 'blood frenzy', () => [666]],
		harvest: ['Dragon Harvest', 'dragon harvest', () => [15]],
		building: ['Building special', 'building buff', () => [biggest().amount / 10 + 1, biggest().id]],
		click: ['Click frenzy', 'click frenzy', () => [777]],
		dragonflight: ['Dragonflight', 'dragonflight', () => [1111]],
		devastation: ['Devastation', 'devastation', () => [biggest().amount * 0.01 + 1]],
		sugar: ['Sugar frenzy', 'sugar frenzy', () => [3]],
		blessing: ['Sugar blessing', 'sugar blessing', () => [1]],
		sale: ['Everything must go', 'everything must go', () => [5]],
		pixies: ['Crafty pixies', 'pixie luck', () => [2]],
		haggler: ["Haggler's luck", 'haggler luck', () => [2]],
		adept: ['Magic adept', 'magic adept', () => [10]],
		cursed: ['Cursed finger', 'cursed finger', seconds => [Math.min(LIMIT, Game.cookiesPs * seconds)]],
		clot: ['Clot', 'clot', () => [0.5]],
		misery: ["Haggler's misery", 'haggler misery', () => [2]],
		goblins: ['Nasty goblins', 'pixie misery', () => [2]],
		inept: ['Magic inept', 'magic inept', () => [5]]
	};
	const GOOD = ['frenzy', 'elder', 'harvest', 'building', 'click', 'dragonflight', 'devastation', 'sugar', 'blessing', 'sale', 'pixies', 'haggler', 'adept'];
	const BAD_BUFFS = ['clot', 'building debuff', 'haggler misery', 'pixie misery', 'magic inept', 'loan 1 interest', 'loan 2 interest', 'loan 3 interest'];
	// Held forever, these would stop all baking, rain cookies without end or keep gifts away.
	const PASSING_BUFFS = BAD_BUFFS.concat('cursed finger', 'cookie storm', 'gifted out');

	// Seconds that each effect lasts when it comes from a golden cookie, before any upgrades.
	const COMBOS = {
		frenzy_click: ['Frenzy and Click frenzy', { frenzy: 77, click: 13 }],
		building_click: ['Frenzy, building, Click frenzy', { frenzy: 77, building: 30, click: 13 }],
		building_dragon: ['Frenzy, building, Dragonflight', { frenzy: 77, building: 30, dragonflight: 10 }],
		harvest_click: ['Dragon Harvest, Click frenzy', { frenzy: 77, harvest: 60, click: 13 }],
		elder_click: ['Elder frenzy, Click frenzy', { elder: 6, click: 13 }],
		everything: ['All of them at once', { frenzy: 77, elder: 6, harvest: 60, building: 30, click: 13, dragonflight: 10 }]
	};
	const LUMPS = [['any', 'Let luck decide'], ['0', 'Normal'], ['1', 'Bifurcated'], ['2', 'Golden'], ['3', 'Meaty'], ['4', 'Caramelized']];

	const names = Game.goldenCookieChoices || [], golden = [['any', 'Let luck decide']];
	for (let n = 0; n + 1 < names.length; n += 2) golden.push([names[n + 1], names[n]]);
	const named = list => Object.keys(list).map(key => [key, list[key][0]]);

	const GROUPS = {
		'Clicking': [
			range('clicks', 'Extra clicks', "On top of the normal clicking, far past the game's own limit.", 0, 2000, 10, 'a second', 0),
			choice('click_power', 'Click power', 'How much more each click makes.', times, 1)
		],
		'Speed': [
			range('speed', 'Game speed', 'Everything goes faster, also sugar lumps, the garden and the market.', 1, 100, 1, '×', 1)
		],
		'Golden cookies': [
			choice('golden_effect', 'What golden cookies bring', 'Every golden cookie has this one effect.', golden, 'any'),
			action('golden_now', 'A golden cookie now', 'Puts one on the screen, with the effect you picked.'),
			range('golden_every', 'Another one every', 'Keeps golden cookies coming this often; 0 is off.', 0, 60, 1, 'seconds', 0),
			toggle('golden_catch', 'Catch them at once', 'Clicks golden cookies and reindeer the moment they appear, at any speed.'),
			action('golden_storm', 'Cookie storm', 'Golden cookies rain down for ten seconds.'),
			action('reindeer_now', 'A reindeer now', 'One reindeer, in any season.'),
			action('reindeer_storm', 'Stampede', 'Twenty reindeer, one after another.')
		],
		'Effects': [
			choice('buff', 'Effect to give', 'What the button "Give the effect" starts.', [['all', 'All good ones']].concat(named(EFFECTS)), 'all'),
			range('buff_minutes', 'How long', 'How long that effect lasts.', 1, 60, 1, 'minutes', 5),
			action('buff_give', 'Give the effect', 'Starts the effect you picked.'),
			toggle('buffs_keep', 'Good effects never end', 'Every good effect stays until you switch this off.'),
			toggle('buffs_shield', 'No bad effects', 'Clots and other bad luck end at once.'),
			action('buffs_clear', 'End bad effects now', 'Ends the ones that are running, though new ones can still come.')
		],
		'Money': [
			action('money_hour', 'An hour of income', 'What your bakery makes in an hour, right now.'),
			action('money_day', 'A day of income', 'What your bakery makes in a day, right now.'),
			action('money_year', 'A year of income', 'What your bakery makes in a year, right now.'),
			action('money_ten', 'Bank times 10', 'Ten times the cookies you have.'),
			action('money_thousand', 'Bank times 1,000', 'A thousand times the cookies you have.'),
			choice('income', 'Income', 'Multiplies everything the bakery makes.', times, 1),
			toggle('free', 'Everything is free', 'Buildings, upgrades, heavenly upgrades and seeds cost nothing.'),
			action('buy_all', 'Buy all I can', 'Every upgrade first, then buildings until the bank is empty.')
		],
		'Sugar lumps': [
			action('lumps_ten', '10 sugar lumps', 'Ready to spend.'),
			action('lumps_thousand', '1,000 sugar lumps', 'Ready to spend.'),
			action('lump_ripe', 'Ripen the lump now', 'Makes the growing sugar lump ready to pick.'),
			choice('lump_type', 'Kind of lump', 'What the growing sugar lump turns out to be.', LUMPS, 'any')
		],
		'Wrinklers': [
			action('wrinklers_fill', 'Fill every spot', 'Wrinklers all around the cookie, without angry grandmas.'),
			action('wrinklers_shiny', 'Make them shiny', 'Shiny ones pay back three times as much.'),
			action('wrinklers_feed', 'Feed them a day', "Each one swallows a day of your bakery's income."),
			action('wrinklers_pop', 'Pop them all', 'Pops every wrinkler and gives back what they ate, with more on top.')
		],
		'Combo practice': [
			choice('combo', 'Combo', 'The effects to practise with.', named(COMBOS), 'frenzy_click'),
			action('combo_start', 'Start the combo', 'The effects begin after three seconds. Then click away.'),
			action('combo_retry', 'Try again', 'Goes back to just before the start, and starts again.'),
			toggle('combo_slow', 'Slow motion', 'Half speed, to get the order right.')
		],
		'Toys': [
			toggle('toy_rain', 'Cookie rain', 'Cookies fall over the whole bakery.'),
			toggle('toy_rainbow', 'Rainbow bakery', 'All the colours slowly go round.'),
			toggle('toy_giant', 'Jelly cookie', 'The big cookie swells up and wobbles.'),
			toggle('toy_box', 'Toy box', 'Cookies in the milk that you can pick up and throw.'),
			toggle('toy_winklers', 'Winklers', 'Wrinklers turn cute, and squeak.')
		]
	};
	const catalogue = [].concat(...Object.keys(GROUPS).map(group => GROUPS[group].map(one => Object.assign({ group: group }, one))));

	// Each preset sets all of these, so that a tamer one also switches off what a wilder one had on.
	const LADDER = [
		'clicks', 'click_power', 'speed', 'golden_effect', 'golden_every', 'golden_catch', 'buffs_keep', 'buffs_shield', 'income', 'free',
		'toy_rain', 'toy_rainbow', 'toy_giant'
	];
	function preset(id, label, help, more) {
		const values = {};
		for (const one of catalogue) if (LADDER.includes(one.id.slice(8))) values[one.id] = one.default;
		for (const name in more) values['blatant_' + name] = more[name];
		return { id: 'blatant_' + id, label: label, help: help, values: values };
	}
	const presets = [
		preset('spicy', 'Spicy', 'Three times the speed, 100 clicks a second and a golden cookie every half minute.',
			{ speed: 3, clicks: 100, click_power: 2, golden_every: 30, golden_catch: true, buffs_shield: true }),
		preset('wild', 'Wild', 'Ten times the speed, 500 clicks a second, and good effects never end.',
			{ speed: 10, clicks: 500, click_power: 10, income: 10, golden_every: 10, golden_catch: true, buffs_shield: true, buffs_keep: true }),
		preset('nuclear', 'Nuclear', 'Everything as high as it goes, and all of it free.', {
			speed: 100, clicks: 2000, click_power: 1e6, income: 1e6, golden_every: 1, golden_catch: true, buffs_shield: true,
			buffs_keep: true, free: true, toy_rain: true, toy_giant: true
		}),
		preset('calm', 'Back to normal', 'Puts speed, clicks, income and golden cookies back to normal.', {})
	];

	// ---- Helpers

	let on = false;  // whether apply() was called and stop() wasn't
	const want = {};  // the player's values by their short names
	for (const one of catalogue) if ('default' in one) want[one.id.slice(8)] = one.default;
	const DEFAULTS = Object.assign({}, want);

	const say = text => tell({ type: 'note', kind: 'blatant', text: text });
	const count = (n, what) => Beautify(n) + ' ' + what + (Math.floor(n) === 1 ? '' : 's');
	const buildings = () => Object.values(Game.Objects);
	const biggest = () => buildings().reduce((a, b) => b.amount > a.amount ? b : a);
	const ascending = () => !!(Game.OnAscend || Game.AscendTimer > 0);
	const minigame = name => Game.Objects[name] && Game.Objects[name].minigameLoaded && Game.Objects[name].minigame || null;
	const onCopy = () => !!(vault && vault.sandboxed());
	const cheating = yes => { if (vault && vault.cheating) vault.cheating(yes); };  // it keeps cheated achievements from Steam

	// What changes how the game goes. The other values only matter to a button, or are just for looks.
	const WORKING = [
		'clicks', 'click_power', 'speed', 'golden_effect', 'golden_every', 'golden_catch', 'buffs_keep', 'buffs_shield', 'income', 'free', 'lump_type'
	];
	const inUse = () => WORKING.some(name => want[name] !== DEFAULTS[name]);

	function refresh() {
		Game.recalculateGains = 1;
		Game.storeToRefresh = 1;
		Game.upgradesToRebuild = 1;
	}

	// The game's main loop catches nothing, so one error in here would freeze it for good. Whatever fails is
	// switched off until the player changes it.
	const broken = new Set();
	function attempt(name, job, otherwise) {
		if (broken.has(name)) return otherwise;
		try {
			return job();
		} catch (problem) {
			console.error(problem);
			broken.add(name);
			const one = catalogue.find(one => one.id === 'blatant_' + name);
			say((one ? one.label : 'Something') + ' ran into a problem, so it is off for now.');
			return otherwise;
		}
	}

	const hooked = {};
	/** Use one of the game's hooks while `wanted`. A job that fails or gives nonsense leaves the value alone. */
	function hook(kind, name, wanted, job) {
		if (wanted === !!hooked[kind]) return;
		if (wanted) {
			hooked[kind] = value => {
				const now = attempt(name, () => job(value), value);
				return typeof value === 'number' && !Number.isFinite(now) ? value : now;
			};
			Game.registerHook(kind, hooked[kind]);
		} else {
			Game.removeHook(kind, hooked[kind]);
			delete hooked[kind];
		}
		Game.recalculateGains = 1;
	}

	let swapped = [];
	/** Put a function of ours in place of one of the game's. Loading a save makes some of them anew, so this can be called often. */
	function swap(owner, name, make) {
		if (!owner || typeof owner[name] !== 'function' || swapped.some(one => one.owner === owner && one.name === name && owner[name] === one.ours)) return;
		swapped = swapped.filter(one => one.owner !== owner || one.name !== name);
		const old = owner[name], ours = make(old);
		owner[name] = ours;
		swapped.push({ owner, name, old, ours });
	}
	function swapBack(which) {
		for (const one of swapped.filter(which)) if (one.owner[one.name] === one.ours) one.owner[one.name] = one.old;
		swapped = swapped.filter(one => !which(one));
	}

	/** Do something with other values in place for a moment. */
	function having(owner, values, job) {
		const before = {};
		for (const name in values) before[name] = owner[name];
		Object.assign(owner, values);
		try { return job(); } finally { Object.assign(owner, before); }
	}

	const nothing = () => false;
	/** Clicking like this leaves the player's own click, the shimmering veil and Holobore alone. */
	const gently = job => having(Game, {
		Click: Game.Click, lastClick: Game.lastClick, loseShimmeringVeil: nothing, forceUnslotGod: Game.forceUnslotGod && nothing
	}, job);
	const quietly = job => having(Game, { volume: 0, popups: 0 }, job);

	// ---- Numbers stay within reason

	const NUMBERS = [
		'cookies', 'cookiesEarned', 'cookiesReset', 'handmadeCookies', 'cookiesSucked', 'cookiesPsRawHighest', 'cookiesd',
		'prestige', 'heavenlyChips', 'heavenlyChipsSpent', 'heavenlyChipsDisplayed', 'lumps', 'lumpsTotal'
	];
	let sane = {};

	function tame(owner, name, key) {
		const value = owner[name];
		if (value > LIMIT) owner[name] = LIMIT;
		else if (value < -LIMIT || value !== value) owner[name] = sane[key] || 0;
		sane[key] = owner[name];
	}

	/** Players have had saves stuck on Infinity, even after wiping them. Here no number gets that far. */
	function keepSane() {
		for (const name of NUMBERS) tame(Game, name, name);
		for (const me of buildings()) tame(me, 'totalCookies', me.name);
		for (const me of Game.wrinklers) tame(me, 'sucked', 'wrinkler' + me.id);
	}

	// ---- Clicking

	let clicksDue = 0;

	function click(passed) {
		clicksDue = Math.min(want.clicks / 4 + 1, clicksDue + want.clicks * passed / 1000);
		if (clicksDue < 1 || ascending()) return;
		const hit = () => { Game.lastClick = 0; Game.ClickCookie(0); };
		gently(() => {
			hit();  // one to see and hear, and the rest in silence
			quietly(() => having(Game.prefs, { particles: 0, numbers: 0 }, () => { for (clicksDue--; clicksDue >= 1; clicksDue--) hit(); }));
		});
	}

	// ---- Speed

	const SHARE = 0.35;  // of the time may go into running ahead, so the page stays quick
	let inside = false, owed = 0, fuel = 0, fuelAt = 0, savedAt = 0, slowTurn = false;
	const pace = { at: 0, wanted: 0, done: 0, told: 0 };

	/** Move what follows the real clock, as if this many milliseconds had gone by. The dates of the run stay, because they tell runs apart. */
	function passTime(ms) {
		const garden = minigame('Farm'), temple = minigame('Temple');
		Game.lumpT -= ms;
		if (garden && !garden.freeze) garden.nextStep -= ms;
		if (garden) garden.nextSoil -= ms;
		if (temple) temple.swapT -= ms;
	}

	/** Run frames ahead of time after each normal one. */
	function runAhead() {
		const extra = want.speed - 1, start = performance.now(), minute = Game.fps * 60, bounds = Game.l.getBounds();
		fuel = Math.min(document.hidden ? 300 : 30, fuel + (start - fuelAt) * SHARE);
		fuelAt = start;
		owed = Math.min(owed + extra, extra * 10);
		pace.wanted += extra;
		inside = true;
		try {
			having(Game.l, { getBounds: () => bounds }, () => {  // asking for the real ones costs more than the frame itself
				while (owed >= 1 && !Game.OnAscend && performance.now() - start < fuel) {
					// Leave out the frames that save, tell Steam how you are doing, or ask the website for news.
					if (Game.T % minute === 0 || Game.T % (minute / 2) === 29) Game.T++;
					passTime(1000 / Game.fps);
					Game.Logic();
					if (want.golden_catch) catchAll();
					owed--;
					pace.done++;
				}
			});
		} finally {
			delete Game.l.getBounds;
			inside = false;
			fuel -= performance.now() - start;
		}
	}

	/** The skipped frames could be all the ones that save, so ask for a save every minute of real time. */
	function saveOnTime(now) {
		if (now - savedAt < 60000) return;
		savedAt = now;
		if (Game.prefs.autosave) Game.toSave = true;
	}

	function tellPace(now) {
		if (now - pace.at < 10000) return;
		const share = pace.wanted ? pace.done / pace.wanted : 1;
		if (pace.at && share < 0.8 && pace.told !== want.speed) {
			pace.told = want.speed;
			say('This computer manages about ' + Math.max(1, Math.round(share * (want.speed - 1) + 1)) + ' times the speed.');
		}
		Object.assign(pace, { at: now, wanted: 0, done: 0 });
	}

	/** Runs at the end of each of the game's own frames, before it saves. */
	function afterFrame() {
		if (inside) return;
		if (want.speed > 1 && !Game.OnAscend && !slowly()) {
			attempt('speed', runAhead);
			attempt('speed', () => { saveOnTime(Date.now()); tellPace(Date.now()); });
		}
		if (want.toy_giant) {
			Game.BigCookieSize = 1.5 + 0.1 * Math.sin(performance.now() / 170);
			Game.BigCookieSizeD = 0;
		}
		keepSane();
	}

	// ---- Golden cookies and reindeer

	const aimed = new WeakSet();
	let nextGolden = 0, herd = 0, nextDeer = 0;

	function aim(one) {
		if (one.type !== 'golden' || one.force || want.golden_effect === 'any') return;
		one.force = want.golden_effect;
		aimed.add(one);
	}

	function spawn(type) {
		const one = new Game.shimmer(type, { noWrath: true });
		aim(one);
		return true;
	}

	/** Popping one twice would pay twice in 2.053, so each is only touched while it is still there. */
	function catchAll() {
		gently(() => {
			for (const one of Game.shimmers.slice()) {
				aim(one);
				if (Game.shimmers.includes(one) && (!one.wrath || one.force)) one.pop();
			}
		});
	}

	function watchGolden(now) {
		if (want.golden_effect !== 'any') Game.shimmers.forEach(aim);
		if (want.golden_every > 0 && now >= nextGolden && !ascending()) {
			nextGolden = now + want.golden_every * 1000;
			if (Game.shimmers.length < MOST_COOKIES) spawn('golden');
		}
		if (herd > 0 && now >= nextDeer) {
			nextDeer = now + 150;
			herd--;
			spawn('reindeer');
		}
		if (want.golden_catch) catchAll();
	}

	// ---- Effects

	function give(name, seconds) {
		const [, type, strength] = EFFECTS[name];
		return Game.gainBuff(type, seconds, ...strength(seconds));
	}

	const typeOf = buff => buff.type && buff.type.name;
	const badOnes = () => Object.keys(Game.buffs).filter(name => BAD_BUFFS.includes(typeOf(Game.buffs[name])));

	function giveChosen() {
		const chosen = want.buff === 'all' ? GOOD : [want.buff];
		for (const name of chosen) give(name, want.buff_minutes * 60);
		say((chosen.length > 1 ? 'All the good effects' : EFFECTS[want.buff][0]) + ' for ' + count(want.buff_minutes, 'minute') + '.');
		return true;
	}

	function keepBuffs() {
		for (const buff of Object.values(Game.buffs)) if (!PASSING_BUFFS.includes(typeOf(buff))) buff.time = Math.max(buff.time, buff.maxTime);
	}

	function clearBad() {
		const bad = badOnes();
		bad.forEach(name => Game.killBuff(name));
		return bad.length > 0;
	}

	// ---- Money

	function earn(amount) {
		amount = Math.min(LIMIT, amount);
		Game.Earn(amount);
		keepSane();
		say(Game.cookies >= LIMIT ? 'That is as many cookies as the game can handle.' : 'Added ' + count(amount, 'cookie') + '.');
		return true;
	}

	/** A bakery that makes nothing yet still gets something to start with. */
	const income = hours => earn(Math.max(Game.unbuffedCps * 3600 * hours, 100 * hours));

	function makeFree() {
		swap(Game, 'modifyBuildingPrice', old => (me, price) => me.amount < MOST_BUILDINGS ? 0 : old(me, price));
		swap(Game.Upgrade.prototype, 'getPrice', () => () => 0);
		swap(minigame('Farm'), 'getCost', () => () => 0);
	}

	// Buying a lot takes a while, so it goes on for as long as it takes, a few milliseconds at a time.
	let shopping = null;

	function* buyAll() {
		let upgrades = 0, owned = Game.BuildingsOwned;
		const most = me => Math.min(MOST_BUILDINGS, want.free ? me.amount + 100 : MOST_BUILDINGS), goals = new Map(buildings().map(me => [me, most(me)]));
		for (let step = 10, more = true; more || step > 1;) {
			if (!more) step = 1;
			more = false;
			for (const me of Game.UpgradesInStore.slice()) {
				if (me.bought || !me.unlocked || me.isVaulted() || ['toggle', 'tech'].includes(me.pool) || !me.canBuy()) continue;
				quietly(() => me.buy(1));
				if (me.bought) { upgrades++; more = true; }
				yield;
			}
			if (Game.upgradesToRebuild) Game.RebuildUpgrades();
			for (const me of buildings().reverse()) {
				if (me.amount + step > goals.get(me) || me.getSumPrice(step) > Game.cookies) continue;
				quietly(() => having(Game, { buyMode: 1 }, () => me.buy(step)));
				more = true;
				yield;
			}
		}
		owned = Game.BuildingsOwned - owned;
		const bought = [upgrades && count(upgrades, 'upgrade'), owned && count(owned, 'building')].filter(Boolean).join(' and ');
		say(bought ? 'Bought ' + bought + '.' : 'There was nothing you could afford.');
	}

	function shop() {
		const end = performance.now() + 5;
		while (shopping && performance.now() < end) if (shopping.next().done) shopping = null;
	}

	// ---- Sugar lumps

	/** The game hides sugar lumps until the first billion cookies. */
	function startLumps() {
		if (Game.lumpsTotal > -1) return;
		Game.gainLumps(0);
		Game.lumpT = Date.now();
		Game.computeLumpType();
		if (Game.ascensionMode !== 1) Game.addClass('lumpsOn');
	}

	function giveLumps(n) {
		startLumps();
		Game.gainLumps(n);
		say('Added ' + count(n, 'sugar lump') + '.');
		return true;
	}

	function ripen() {
		Game.computeLumpTimes();
		Game.lumpT = Date.now() - Game.lumpRipeAge - 1000;
		return true;
	}

	const aimLump = () => { if (want.lump_type !== 'any' && Game.lumpsTotal > -1) Game.lumpCurrentType = Number(want.lump_type); };
	const letLumpBe = () => { if (Game.lumpsTotal > -1) Game.computeLumpType(); };

	// ---- Wrinklers

	const wrinklers = () => Game.wrinklers.filter(me => me.phase > 0);

	function fillSpots() {
		for (const me of Game.wrinklers) {
			if (me.id >= Game.getWrinklersMax() || me.phase > 0) continue;
			Game.SpawnWrinkler(me);
			me.close = 1;  // no need to crawl up first
		}
		return true;
	}

	function makeShiny() {
		for (const me of wrinklers()) { me.type = 1; me.hp = Game.wrinklerHP * 3; }
		return true;
	}

	function feed() {
		const meal = Math.max(Game.unbuffedCps * 86400, 100);
		for (const me of wrinklers()) me.sucked += meal;
		say('Each wrinkler swallowed ' + count(meal, 'cookie') + '.');
		return true;
	}

	// ---- Combo practice

	const READY = 3000;  // time to get to the big cookie
	let moment = null;  // the game just before the start
	let round = null;  // { at, name, start, normal } the attempt that is under way
	const best = {};

	/** How much longer effects last with the player's upgrades, aura and spirits. The game only works this out in the middle of a click. */
	function lasting() {
		const longer = { 'Get lucky': 2, 'Lasting fortune': 1.1, 'Lucky digit': 1.01, 'Lucky number': 1.01, 'Green yeast digestives': 1.01, 'Lucky payout': 1.01 };
		let times = (1 + Game.auraMult('Epoch Manipulator') * 0.05) * Game.eff('goldenCookieEffDur');
		for (const name in longer) if (Game.Has(name)) times *= longer[name];
		return times * [1, 1.07, 1.05, 1.02][Game.hasGod && Game.hasGod('decadence') || 0];
	}

	const setUp = () => COMBOS[want.combo];
	const buffsOf = name => Object.values(Game.buffs).filter(buff => Object.keys(COMBOS[name][1]).some(effect => EFFECTS[effect][1] === typeOf(buff)));

	function getReady(name) {
		round = { at: Date.now() + READY, name: name, start: null };
		say('Get ready for ' + COMBOS[name][0] + '. It starts in three seconds.');
	}

	function startCombo() {
		finishCombo();
		moment = { name: want.combo, held: { buyMode: Game.buyMode, buyBulk: Game.buyBulk } };
		remember();
		getReady(want.combo);
		return true;
	}

	function remember() {
		moment.save = Game.WriteSave(1);
		moment.at = Date.now();
		moment.saved = Game.lastDate;  // the same by the game's own clock, which is a bit behind
	}

	/** In 2.053 a spirit dropped onto a taken slot leaves a stray one behind, and every save that is loaded later fails halfway. */
	function mendTemple() {
		const temple = minigame('Temple');
		if (temple && temple.slot) delete temple.slot[-1];
	}

	/** Back to the moment before the start, clocks included, as if the attempt had never happened. */
	function retryCombo() {
		finishCombo();
		mendTemple();
		having(Date, { now: () => moment.saved }, () => quietly(() => Game.LoadSave(moment.save, true)));
		passTime(moment.at - Date.now());
		Object.assign(Game, moment.held, { time: Date.now() });
		Game.storeBulkButton(-1);
		remember();
		dropLateSpells();
		getReady(moment.name);
		return true;
	}

	/** Gambler's Fever Dream casts another spell a second later. One from the last attempt must not reach this one. */
	function dropLateSpells() {
		const tower = minigame('Wizard tower'), until = performance.now() + 990;
		if (!tower) return;
		swapBack(one => one.name === 'castSpell');
		swap(tower, 'castSpell', cast => function (spell, how) { return how && how.passthrough && performance.now() < until ? true : cast.apply(this, arguments); });
	}

	function playCombo(now) {
		if (!round) return;
		if (Game.cookiesEarned < round.start) { round = null; return; }  // another game was loaded meanwhile
		if (round.start === null) {
			if (now < round.at) return;
			const times = lasting(), effects = COMBOS[round.name][1];
			Object.assign(round, { start: Game.cookiesEarned, normal: Game.unbuffedCps });
			for (const name in effects) give(name, Math.ceil(effects[name] * times));
			round.effects = buffsOf(round.name).length;
		} else if (buffsOf(round.name).length < round.effects) finishCombo();  // over as soon as the first one runs out
	}

	function finishCombo() {
		const done = round;
		round = null;
		if (!done || done.start === null) return;
		const earned = Math.max(0, Game.cookiesEarned - done.start), record = best[done.name];
		const like = done.normal > 0 && earned > 0 ? ', like ' + Game.sayTime(earned / done.normal * Game.fps, -1) + ' of normal baking' : '';
		best[done.name] = Math.max(earned, record || 0);
		say('That made ' + count(earned, 'cookie') + like + '. '
			+ (record >= earned ? 'Your best is ' + count(record, 'cookie') + '.' : record ? 'Your best so far!' : 'That is the one to beat.'));
	}

	const slowly = () => want.combo_slow && onCopy();

	/** Every other frame is left out, and the clocks wait for it. */
	function goSlowly() {
		swap(Game, 'Logic', old => function () {
			slowTurn = !slowTurn;
			if (slowTurn) return attempt('combo_slow', () => passTime(-1000 / Game.fps));
			return old.apply(this, arguments);
		});
	}

	// ---- Toys

	let rain = null, rainbow = null, ownToys = null;

	function drawRain() {
		const { canvas, ctx, drops } = rain, wide = Game.windowW, high = Game.windowH;
		if (canvas.width !== wide || canvas.height !== high) Object.assign(canvas, { width: wide, height: high });
		ctx.clearRect(0, 0, wide, high);
		for (const drop of drops) {
			drop.y += drop.speed;
			drop.turn += drop.spin;
			if (drop.y > high + 40) Object.assign(drop, { x: Math.random() * wide, y: -40 });
			ctx.save();
			ctx.translate(drop.x + Math.sin(drop.y / 60) * 12, drop.y);
			ctx.rotate(drop.turn);
			ctx.drawImage(Pic('icons.png'), 10 * 48, 0, 48, 48, -drop.size / 2, -drop.size / 2, drop.size, drop.size);
			ctx.restore();
		}
	}

	function setRain(yes) {
		if (yes === !!rain) return;
		if (yes) {
			const canvas = document.createElement('canvas'), some = (low, high) => low + Math.random() * (high - low);
			canvas.style.cssText = 'position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;z-index:100000;';
			Game.l.appendChild(canvas);
			const drops = Array.from({ length: 70 }, () => ({
				x: some(0, Game.windowW), y: some(-Game.windowH, 0), speed: some(4, 11), size: some(20, 48), turn: some(0, 6), spin: some(-0.08, 0.08)
			}));
			rain = { canvas, ctx: canvas.getContext('2d'), drops };
		} else {
			rain.canvas.remove();
			rain = null;
		}
		hook('draw', 'toy_rain', yes, drawRain);
	}

	function setRainbow(yes) {
		if (yes === !!rainbow) return;
		if (yes) {
			rainbow = document.createElement('style');
			rainbow.textContent = '@keyframes blatantRainbow{to{filter:hue-rotate(360deg)}}#game{animation:blatantRainbow 20s linear infinite}';
			document.head.appendChild(rainbow);
		} else {
			rainbow.remove();
			rainbow = null;
		}
	}

	/** Two of the game's own jokes, which it only plays once in ten thousand starts. */
	function setOwnToys(box, winklers) {
		if (!ownToys) ownToys = { TOYS: Game.TOYS, WINKLERS: Game.WINKLERS };
		Game.TOYS = box ? 1 : ownToys.TOYS;
		Game.WINKLERS = winklers ? 1 : ownToys.WINKLERS;
		if (!Game.TOYS && Game.toys) {
			for (const toy of Game.toys) toy.l.remove();  // invisible, but they would still catch clicks
			Game.toys = Game.Toy = undefined;
		}
		if (!box && !winklers) ownToys = null;
	}

	// ---- What the host calls

	function apply(values) {
		for (const name in want) {
			const value = values['blatant_' + name];
			if (value === undefined || value === want[name]) continue;
			want[name] = value;
			broken.delete(name);
			if (name === 'speed') Object.assign(pace, { at: 0, wanted: 0, done: 0 });
		}
		if (!on) savedAt = Date.now();
		on = true;
		if (inUse()) cheating(true);
		hook('logic', 'frames', true, afterFrame);
		hook('cps', 'income', want.income !== 1, value => value * want.income);
		hook('cookiesPerClick', 'click_power', want.click_power !== 1, value => value * want.click_power);
		if (want.free) attempt('free', makeFree); else swapBack(one => ['modifyBuildingPrice', 'getPrice', 'getCost'].includes(one.name));
		if (slowly()) goSlowly(); else swapBack(one => one.name === 'Logic');
		if (want.golden_effect === 'any') letCookiesBe();
		if (want.lump_type === 'any' && lumpAimed) letLumpBe();
		lumpAimed = want.lump_type !== 'any';
		attempt('toy_rain', () => setRain(want.toy_rain));
		attempt('toy_rainbow', () => setRainbow(want.toy_rainbow));
		attempt('toy_box', () => setOwnToys(want.toy_box, want.toy_winklers));
		refresh();
	}

	let lumpAimed = false, tickAt = 0;
	const letCookiesBe = () => Game.shimmers.forEach(one => { if (aimed.has(one)) one.force = ''; });

	function tick(now) {
		if (!on) return;
		if (now < tickAt) {  // the computer's clock was set back, so nothing may wait for a time from before
			nextGolden = nextDeer = 0;
			savedAt = pace.at = now;
			if (round) round.at -= tickAt - now;
		}
		const passed = Math.min(1000, Math.max(0, now - tickAt));
		tickAt = now;
		if (inUse()) cheating(true);
		mendTemple();
		if (want.clicks > 0) attempt('clicks', () => click(passed));
		attempt('golden_every', () => watchGolden(now));
		if (want.buffs_keep) attempt('buffs_keep', keepBuffs);
		if (want.buffs_shield) attempt('buffs_shield', clearBad);
		if (want.free) attempt('free', makeFree);
		attempt('lump_type', aimLump);
		attempt('combo', () => playCombo(now));
		if (shopping) attempt('buy_all', shop);
	}

	const ACTIONS = {
		golden_now: () => spawn('golden'),
		golden_storm: () => !!Game.gainBuff('cookie storm', 10, 7),
		reindeer_now: () => spawn('reindeer'),
		reindeer_storm: () => { herd = 20; return true; },
		buff_give: giveChosen,
		buffs_clear: clearBad,
		money_hour: () => income(1),
		money_day: () => income(24),
		money_year: () => income(24 * 365),
		money_ten: () => earn(Game.cookies * 9),
		money_thousand: () => earn(Game.cookies * 999),
		buy_all: () => { shopping = shopping || buyAll(); return true; },
		lumps_ten: () => giveLumps(10),
		lumps_thousand: () => giveLumps(1000),
		lump_ripe: ripen,
		wrinklers_fill: fillSpots,
		wrinklers_shiny: makeShiny,
		wrinklers_feed: feed,
		wrinklers_pop: () => { Game.CollectWrinklers(); return true; },
		combo_start: startCombo,
		combo_retry: retryCombo
	};

	function act(id) {
		const name = String(id).replace('blatant_', '');
		if (!on || !ACTIONS[name] || unavailable()[id]) return false;
		broken.delete(name);
		const done = attempt(name, ACTIONS[name], null);
		if (done !== false) cheating(true);  // also when it broke halfway
		keepSane();
		refresh();
		return !!done;
	}

	function unavailable() {
		const reasons = {};
		const because = (reason, ...list) => { for (const name of list) if (!reasons['blatant_' + name]) reasons['blatant_' + name] = reason; };
		for (const name of broken) if (name in want) because('It ran into a problem. Change it to try again.', name);
		if (ascending()) because('Finish ascending first.', ...Object.keys(ACTIONS));
		if (!onCopy()) because('Only on a copy of your save.', 'combo', 'combo_start', 'combo_retry', 'combo_slow');
		if (!moment) because('Press "Start the combo" first.', 'combo_retry');
		if (Game.ascensionMode === 1) because('This kind of run has no sugar lumps.', 'lumps_ten', 'lumps_thousand', 'lump_ripe', 'lump_type');
		if (!(Game.lumpsTotal > -1)) because('Sugar lumps start at a billion cookies.', 'lump_ripe', 'lump_type');
		if (!wrinklers().length) because('There are no wrinklers.', 'wrinklers_shiny', 'wrinklers_feed', 'wrinklers_pop');
		if (!badOnes().length) because('There are no bad effects right now.', 'buffs_clear');
		if (!(Game.cookies >= 1)) because('The bank is empty.', 'money_ten', 'money_thousand');
		if (slowly()) because('Slow motion is on.', 'speed');
		return reasons;
	}

	function stop() {
		if (!on) return;
		on = false;
		cheating(false);
		letCookiesBe();
		if (lumpAimed) letLumpBe();
		for (const kind of Object.keys(hooked)) hook(kind, '', false);
		swapBack(() => true);
		broken.clear();
		attempt('toy_rain', () => setRain(false));
		attempt('toy_rainbow', () => setRainbow(false));
		attempt('toy_box', () => setOwnToys(false, false));
		broken.clear();
		Object.assign(want, DEFAULTS);
		sane = {};
		shopping = round = moment = null;
		lumpAimed = false;
		clicksDue = owed = fuel = herd = nextGolden = 0;
		for (const name in best) delete best[name];
		refresh();
	}

	return { tier: 'blatant', catalogue, presets, apply, act, tick, unavailable, stop };
}
