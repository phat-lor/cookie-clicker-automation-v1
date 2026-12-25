function makeMinigames(tell, vault) {
	// Looks after the garden, the stock market, the grimoire and the pantheon, each only when the player asked for it.
	// It presses the same buttons as a player and knows what a player can know: what the game shows and its rules.
	// It never reads where a stock is heading, never works out how a spell will end, and never reloads the game.

	const SECOND = 1000, MINUTE = 60 * SECOND, HOUR = 60 * MINUTE, DAY = 24 * HOUR;
	const option = (value, label) => ({ value: value, label: label });

	const catalogue = [
		{ id: 'auto_garden', group: 'Garden', label: 'Tend the garden', type: 'toggle', default: false,
			help: 'Plants, picks, weeds and changes the soil, all for the goal below.' },
		{ id: 'auto_garden_goal', group: 'Garden', label: 'Garden goal', type: 'choice', default: 'seeds',
			options: [option('seeds', 'Discover every seed'), option('income', 'More cookies'), option('golden', 'More golden cookies'),
				option('drops', 'Upgrades that plants drop')],
			help: 'When a goal is reached it goes on with more cookies, and a new seed is always saved.' },
		{ id: 'auto_garden_budget', group: 'Garden', label: 'Cookies for seeds', type: 'range', default: 10, min: 1, max: 100, step: 1, unit: '%',
			help: 'The most it spends on seeds, as a share of what you bake.' },
		{ id: 'auto_garden_mine', group: 'Garden', label: 'Use my own plants too', type: 'toggle', default: false,
			help: 'Otherwise whatever you plant by hand is left alone.' },
		{ id: 'auto_garden_soil', group: 'Garden', label: 'Keep my soil', type: 'toggle', default: false,
			help: 'Never changes the soil you picked, even when another one would be quicker.' },

		{ id: 'auto_market', group: 'Stock market', label: 'Trade stocks', type: 'toggle', default: false,
			help: 'Buys what is cheap or climbing and sells it when it turns, going only by the prices on the graph.' },
		{ id: 'auto_market_budget', group: 'Stock market', label: 'Cookies in stocks', type: 'range', default: 25, min: 1, max: 100, step: 1, unit: '%',
			help: 'At most this share of your cookies is in stocks at any time.' },
		{ id: 'auto_brokers', group: 'Stock market', label: 'Hire brokers', type: 'toggle', default: false,
			help: 'While it trades, hires a broker whenever the fees he saves repay him within two days.' },
		{ id: 'auto_market_sell', group: 'Stock market', label: 'Sell all stocks', type: 'action', default: false,
			help: 'Sells everything at the prices of this minute, then rests for a quarter of an hour.',
			confirm: 'Sell all your stocks at the prices of this minute?' },

		{ id: 'auto_spells', group: 'Grimoire', label: 'Cast spells', type: 'toggle', default: false,
			help: 'Casts the spell below at a good moment, and never when it would fail more often than usual.' },
		{ id: 'auto_spell', group: 'Grimoire', label: 'Spell', type: 'choice', default: 'fate',
			options: [option('fate', 'Force the Hand of Fate'), option('goods', 'Conjure Baked Goods'), option('time', 'Stretch Time'),
				option('building', 'Spontaneous Edifice'), option('wrinkler', 'Resurrect Abomination')],
			help: 'Force the Hand of Fate calls a golden cookie and pays best, if somebody clicks the cookie.' },
		{ id: 'auto_spell_when', group: 'Grimoire', label: 'When to cast', type: 'choice', default: 'buff',
			options: [option('buff', 'During a good buff'), option('two', 'During two good buffs'), option('full', 'Whenever magic is full')],
			help: 'A golden cookie or conjured cookies are worth seven times as much in a Frenzy.' },
		{ id: 'auto_spell_keep', group: 'Grimoire', label: 'Magic to keep', type: 'range', default: 10, min: 0, max: 50, step: 5, unit: '%',
			help: 'Leaves this much in the meter, unless it is full, because magic comes back faster the fuller it is.' },

		{ id: 'auto_spirits', group: 'Pantheon', label: 'Place spirits', type: 'toggle', default: false,
			help: 'Puts the best spirits for your play style in the slots, one swap at a time and only when it pays.' },
		{ id: 'auto_spirits_style', group: 'Pantheon', label: 'Play style', type: 'choice', default: 'auto',
			options: [option('auto', 'Whatever I do'), option('active', 'Clicks and golden cookies'), option('idle', 'Only buildings')],
			help: 'Whether to pick spirits for clicking and golden cookies, or for buildings alone.' },
		{ id: 'auto_spirits_keep', group: 'Pantheon', label: 'Swaps to keep', type: 'range', default: 1, min: 0, max: 2, step: 1, unit: 'swaps',
			help: 'Leaves this many for you, and with two or more left the next one comes back within the hour.' },
		{ id: 'auto_spirits_ages', group: 'Pantheon', label: 'Follow Cyclius', type: 'toggle', default: false,
			help: 'Also uses the spirit whose bonus turns with the clock, and takes him out before it turns bad.' },

		{ id: 'auto_pack_up', group: 'Ascension', label: 'Get ready to ascend', type: 'action', default: false,
			help: 'Sells all stocks and picks every ripe plant, then leaves both alone for 15 minutes.',
			confirm: 'Sell all stocks and pick every ripe plant, your own ones too? Ascending would throw them away.' }
	];

	const off = {};
	for (const item of catalogue) if (item.type !== 'action') off[item.id] = item.default;

	const presets = [
		{ id: 'auto_gentle_garden', label: 'Gentle gardener', help: 'Only the garden: it looks for new seeds and spends little.',
			values: Object.assign({}, off, { auto_garden: true, auto_garden_budget: 5 }) },
		{ id: 'auto_trader', label: 'Stock trader', help: 'Only the stock market, with half of your cookies and all the brokers that pay.',
			values: Object.assign({}, off, { auto_market: true, auto_market_budget: 50, auto_brokers: true }) },
		{ id: 'auto_all_minigames', label: 'Run all minigames', help: 'New seeds, stocks with brokers, a spell in every Frenzy and the best spirits.',
			values: Object.assign({}, off, { auto_garden: true, auto_garden_budget: 15, auto_market: true, auto_market_budget: 40, auto_brokers: true,
				auto_spells: true, auto_spirits: true }) },
		{ id: 'auto_no_minigames', label: 'I play them myself', help: 'Leaves all four minigames to you.', values: Object.assign({}, off) }
	];

	const values = Object.assign({}, off);
	let awake = false, gardenRests = 0, marketRests = 0, restRun = '';  // the rests come after selling everything or packing up

	// ---- What everybody needs

	const say = (kind, text) => { tell({ type: 'note', kind: kind, text: text }); };
	const list = names => names.length < 2 ? names.join('') : names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1];
	const some = (names, most) => names.length <= most ? list(names) : names.slice(0, most).join(', ') + ' and ' + (names.length - most) + ' more';
	const income = () => Math.max(Game.unbuffedCps || Game.cookiesPs || 0, 1);  // without buffs, as the game's statistics show it
	const boost = () => Game.cookiesPs / income();
	const thisRun = () => [Game.fullDate, Game.startDate, Game.resets].join();  // changes with an ascension and with another save
	const button = id => { const it = l(id); if (it) it.dispatchEvent(new Event('click')); };  // stays away from the rest of the page

	/** Does what a click would do, but without noise and sparkles as long as the player isn't looking at that minigame. */
	function quietly(M, act) {
		if (M.parent.onMinigame) return act();
		const volume = Game.volume;
		Game.volume = 0;
		try {
			return act();
		} finally {
			Game.volume = volume;
			hideSparkles();
		}
	}

	const hideSparkles = () => { if (Game.sparkles) Game.sparkles.style.display = 'none'; };  // they would show in the corner of the window

	/** How long an amount takes to bake without buffs, in words. */
	function lasting(amount) {
		const minutes = amount / income() / 60;
		if (minutes < 1.5) return 'a minute of baking';
		return minutes < 90 ? Math.round(minutes) + ' minutes of baking' : (minutes / 60).toFixed(minutes < 600 ? 1 : 0) + ' hours of baking';
	}

	/** Why a building's minigame can't be used, or nothing. */
	function missing(name, place, game) {
		const home = Game.Objects[name];
		if (!home) return 'This version of the game has no ' + game;
		if (Game.ascensionMode === 1) return 'There are no minigames in a Born again run';
		if (home.level < 1) return 'Needs a ' + place + ' at level 1, for one sugar lump';
		if (home.amount < 1) return 'Needs a ' + place;
		if (!Game.isMinigameReady(home) || !home.minigame) return 'The ' + game + ' is still loading';
		return '';
	}

	const minigame = name => missing(name, '', '') ? null : Game.Objects[name].minigame;

	/** The good buffs that are running: what they multiply and how many seconds the last of them has left. */
	function goodBuffs() {
		const good = Object.values(Game.buffs || {}).filter(b => b && ((b.multCpS || 1) >= 2 || (b.multClick || 1) >= 2));
		return { count: good.length, names: good.map(b => b.dname || b.name), left: Math.max(0, ...good.map(b => b.time / Game.fps)) };
	}

	const badBuffs = () => Object.values(Game.buffs || {}).some(b => b && b.multCpS !== undefined && b.multCpS < 1);

	// What has to survive a restart of the game: which plants are ours.
	const STORE = 'cookie clicker automation minigames';

	function recall() {
		try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch (problem) { return {}; }
	}

	function remember(what) {
		try { localStorage.setItem(STORE, JSON.stringify(what)); } catch (problem) { /* then not */ }
	}

	// ---- Garden

	function makeGarden() {
		const TILES = Array.from({ length: 36 }, (_, t) => t), X = t => t % 6, Y = t => Math.floor(t / 6);
		const AROUND = TILES.map(t => TILES.filter(o => o !== t && Math.abs(X(o) - X(t)) < 2 && Math.abs(Y(o) - Y(t)) < 2));
		const BESIDE = TILES.map(t => AROUND[t].filter(o => X(o) === X(t) || Y(o) === Y(t)));

		// What a harvest pays: minutes of baking, but at most this share of the bank.
		const PAYS = { bakeberry: [30, 0.03], chocoroot: [3, 0.03], whiteChocoroot: [3, 0.03], queenbeet: [60, 0.04], duketater: [120, 0.08] };
		// The upgrades that ripe plants drop, and how often.
		const DROPS = {
			bakerWheat: ['Wheat slims', 0.001], bakeberry: ['Bakeberry cookies', 0.015], elderwort: ['Elderwort biscuits', 0.01],
			drowsyfern: ['Fern tea', 0.01], greenRot: ['Green yeast digestives', 0.005], ichorpuff: ['Ichor syrup', 0.005],
			duketater: ['Duketater cookies', 0.005]
		};
		const MOULDS = ['brownMold', 'crumbspore'];  // what an old weed may leave behind when it is pulled out
		const STEPS = 4000, PATIENCE = 0.005;  // how long a layout is improved, and how much a growth tick of waiting costs
		const TICK = 240;  // seconds between growth ticks, on average over the soils it uses

		let M = null;  // the game's garden, looked up anew every time
		let ways = [], waysOf = null;  // which neighbours make which plant
		let theirs = [], alone = 0, seen = null, seenStep = 0, stored = '', found = 0;  // what the player planted by hand, and the plot at the last look
		let plan = null, search = null, step = 0, planned = '', plannedAt = 0, planPurse = 0;
		let purse = null, baked = 0, wages = 0, wagesFrom = null;  // cookies for seeds, and how many come in per second
		let nextLook = 0, did = null, news = false, reportedAt = 0, boomAt = 0, seeking = '', told = '';

		// ---- What the plot shows

		const pace = kind => kind.ageTick + kind.ageTickR / 2;  // what a plant ages in a growth tick
		const ripening = kind => kind.mature / pace(kind);  // growth ticks from seed to ripe
		const lifetime = kind => kind.immortal ? Infinity : 100 / pace(kind);
		const ripe = plant => plant.age >= plant.kind.mature;
		const until = plant => Math.max(0, (plant.kind.mature - plant.age) / pace(plant.kind));  // growth ticks until it is ripe
		const fading = plant => !plant.kind.immortal && plant.age + Math.ceil(plant.kind.ageTick + plant.kind.ageTickR) >= 100;
		const ripeShare = kind => kind.immortal ? 1 : Math.max(0.02, 1 - kind.mature / 100 - 0.5 / lifetime(kind));  // part of its life that it is ripe
		const known = key => !!M.plants[key] && !!M.plants[key].unlocked;
		const open = () => TILES.filter(t => M.isTileUnlocked(X(t), Y(t)));
		const mayTouch = t => !theirs[t] || values.auto_garden_mine;

		function read() {
			return TILES.map(t => {
				const [id, years] = M.plot[Y(t)][X(t)];
				return id ? { kind: M.plantsById[id - 1], age: years } : null;
			});
		}

		/** Tells the player's plants from the rest: only a hand can plant something between two growth ticks. */
		function notice() {
			const grew = M.nextStep !== seenStep, ours = seen ? null : recall().garden || [];
			const now = TILES.map(t => M.plot[Y(t)][X(t)].slice());
			now.forEach(([id, years], t) => {
				const wild = !id || M.plantsById[id - 1].weed || !M.plantsById[id - 1].unlocked;
				if (!seen) theirs[t] = !wild && ours[t] !== id;
				else if (id !== seen[t][0] || years < seen[t][1]) theirs[t] = !wild && !grew;
			});
			const before = seen ? alone : 0;
			alone = theirs.filter(it => it).length;
			if (alone > before && !values.auto_garden_mine)
				once('Your own ' + (alone > 1 ? alone + ' plants are' : 'plant is') + ' left alone, unless you switch on "Use my own plants too"');
			seen = now;
			seenStep = M.nextStep;
			if (M.plantsUnlockedN < found) plan = search = null;  // the player has sacrificed the garden
			found = M.plantsUnlockedN;
		}

		/** Stores which plants are ours, for after a restart of the game. What grows on a copy of the save doesn't count. */
		function rememberOurs() {
			if (vault && vault.sandboxed && vault.sandboxed()) return;
			const ours = TILES.map(t => theirs[t] ? 0 : seen[t][0]);
			if (ours.join() === stored) return;
			stored = ours.join();
			remember({ garden: ours });
		}

		// ---- What can grow from what

		/** Tries neighbours in the game's own rules, which are the same for everyone, instead of keeping a copy of them. */
		function readWays() {
			const keys = Object.keys(M.plants), near = {}, alone = {}, found = [];
			keys.forEach(key => { near[key] = 0; });
			const sprouts = (a, na, b, nb) => {
				near[a] = na;
				if (b) near[b] = nb;
				const list = M.getMuts(near, near);
				near[a] = 0;
				if (b) near[b] = 0;
				return list;
			};
			for (const a of keys) {
				alone[a] = [];
				for (let n = 1; n <= 8; n++) for (const [child, chance] of sprouts(a, n)) {
					const before = found.find(way => way.child === child && way.a === a);
					if (before) before.most = n;
					else found.push({ child: child, chance: chance, a: a, na: n, b: '', nb: 0, most: n });
					if (n < 4) alone[a].push(child);
				}
			}
			keys.forEach((a, i) => keys.slice(i + 1).forEach(b => [1, 3].forEach(n => sprouts(a, n, b, n).forEach(([child, chance]) => {
				if (alone[a].includes(child) || alone[b].includes(child) || found.some(way => way.child === child && way.a === a && way.b === b)) return;
				found.push({ child: child, chance: chance, a: a, na: n, b: b, nb: n, most: 8 });
			}))));
			return found;
		}

		/** Growth ticks until everything that needs this plant could be found, the longest way counting. */
		function road(key, path) {
			let longest = 0;
			for (const way of ways) {
				if ((way.a !== key && way.b !== key) || known(way.child) || path.includes(way.child)) continue;
				const other = way.a === key ? way.b : way.a, wait = Math.max(ripening(M.plants[key]), other ? ripening(M.plants[other]) : 0);
				longest = Math.max(longest, wait + 1 / (way.chance * (way.na > 7 ? 4 : 8)) + road(way.child, path.concat(key)));
			}
			if (key === 'meddleweed') for (const mould of MOULDS) if (!known(mould)) longest = Math.max(longest, 20 + road(mould, path.concat(key)));
			return ripening(M.plants[key]) + longest;
		}

		/** The unknown plants that known neighbours can make, each with its weight. Those already growing don't count. */
		function hunts(plot) {
			const growing = plot.filter(plant => plant).map(plant => plant.kind.key), goals = {};
			const wanted = key => M.plants[key] && !known(key) && !growing.includes(key);
			const usable = key => !key || (known(key) && M.plants[key].plantable);
			const goal = key => goals[key] = goals[key] || { child: key, ways: [], lonely: false, weeds: false };
			for (const way of ways) if (wanted(way.child) && usable(way.a) && usable(way.b)) goal(way.child).ways.push(way);
			if (wanted('meddleweed')) goal('meddleweed').lonely = true;  // it comes up by itself where nothing is near
			if (known('meddleweed')) MOULDS.filter(wanted).forEach(key => { goal(key).weeds = true; });
			const all = Object.values(goals);
			for (const one of all) one.weight = road(one.child, []) + 150;
			const top = Math.max(...all.map(one => one.weight));
			for (const one of all) one.weight /= top;
			return all;
		}

		// ---- Looking for a good layout

		/** The chance that at least `n` of `all` neighbours are ripe, when each is ripe for that part of the time. */
		function enough(all, n, part) {
			let sum = 0;
			for (let i = n; i <= all; i++) {
				let picks = 1;  // how many ways there are to pick the ripe ones
				for (let j = 0; j < i; j++) picks = picks * (all - j) / (j + 1);
				sum += picks * Math.pow(part, i) * Math.pow(1 - part, all - i);
			}
			return sum;
		}

		// Slow plants that need others of their own kind are sown and cleared together, so that they are ripe together.
		const together = (way, kind) => way.na > 1 && !way.b && !kind.immortal && ripeShare(kind) < 0.5;

		/** The part of the time in which this way can work, with so many neighbours of either kind. */
		function overlap(way, a, b, manyA, manyB) {
			if (manyA < way.na || manyA > way.most || manyB < way.nb) return 0;
			if (!b) return together(way, a) ? ripeShare(a) * (way.na > 4 ? 0.6 : 0.8) : enough(manyA, way.na, ripeShare(a));
			const apart = enough(manyA, way.na, ripeShare(a)) * enough(manyB, way.nb, ripeShare(b));
			const longer = Math.max(lifetime(a), lifetime(b));
			if (longer === Infinity || way.na > 1) return apart;
			return Math.max(apart, Math.min(lifetime(a) * ripeShare(a), lifetime(b) * ripeShare(b)) / longer);  // sown so that they are ripe together
		}

		/** All that the search needs to know: the plants it may use, the tiles it may change, and what a layout is worth. */
		function survey(plot, goals) {
			const names = new Set(goals.some(goal => goal.weeds) ? ['meddleweed'] : []);
			goals.forEach(goal => goal.ways.forEach(way => { names.add(way.a); if (way.b) names.add(way.b); }));
			const kinds = [null, ...[...names].map(key => M.plants[key])], each = tell => kinds.map(kind => kind ? tell(kind) : 0);
			const place = key => key ? kinds.findIndex(kind => kind && kind.key === key) : 0;
			const tiles = open(), has = [], wait = [], fixed = [];
			for (const t of TILES) {
				const plant = plot[t];
				has[t] = plant ? place(plant.kind.key) || -1 : 0;
				wait[t] = plant ? until(plant) : 0;
				fixed[t] = !tiles.includes(t) || !!(plant && (!mayTouch(t) || !plant.kind.unlocked));
			}
			const list = [];
			goals.forEach((goal, g) => goal.ways.forEach(way => {
				const a = place(way.a), b = place(way.b), odds = [];
				for (let n = 0; n < 81; n++) odds[n] = way.chance * overlap(way, kinds[a], kinds[b], Math.floor(n / 9), n % 9);
				list.push({ g: g, a: a, na: way.na, b: b, nb: way.nb, odds: odds });
			}));
			const cost = each(price);
			return {
				goals: goals, kinds: kinds, ways: list, price: cost, fresh: each(ripening), shares: each(ripeShare), stays: each(kind => kind.immortal ? 1 : 0),
				has: has, wait: wait, fixed: fixed, free: tiles.filter(t => !fixed[t]), near: TILES.map(t => AROUND[t].filter(o => tiles.includes(o))),
				reach: Math.min(purse + wages * DAY / SECOND, spare()), dearest: TILES.map(t => plot[t] && plot[t].kind.immortal ? 10 : 1),
				weed: place('meddleweed'), limit: Math.min(purse + 3 * wages * TICK, spare()), upkeep: kinds.map((kind, k) => upkeep(kinds, list, cost, k)),
				common: [1, 2].map(n => each(kind => 1 - ways.filter(way => way.a === kind.key && !way.b && way.na === n).reduce((p, way) => p * (1 - way.chance), 1)))
			};
		}

		/** What a kind costs per growth tick when it is sown again and again, but only while its slower partner is ripe. */
		function upkeep(kinds, list, price, k) {
			if (!k || kinds[k].immortal) return 0;
			const parts = list.filter(way => way.a === k || way.b === k).map(way => {
				const other = kinds[way.a === k ? way.b : way.a];
				return other && lifetime(other) > lifetime(kinds[k]) ? ripeShare(other) : 1;
			});
			return price[k] / lifetime(kinds[k]) * Math.max(kinds[k].weed ? 1 : 0, ...parts);
		}

		/** Makes the function that says how promising a layout is: likely and important finds count, seeds cost. */
		function makeWorth(f) {
			const n = f.kinds.length, count = new Int8Array(n), first = new Float64Array(n), last = new Float64Array(n);
			const rate = new Float64Array(f.goals.length), later = Array.from({ length: 2000 }, (_, i) => Math.exp(-PATIENCE * i));
			const chips = M.parent.amount >= M.soils.woodchips.req, earned = wages * TICK, hour = 3600 * income();
			const lonely = f.goals.findIndex(goal => goal.lonely), weeds = f.goals.map((goal, g) => goal.weeds ? g : -1).filter(g => g >= 0);

			function seedling(lay, t) {
				count.fill(0); first.fill(1e9); last.fill(0);
				let any = 0, calm = 1;
				for (const o of f.near[t]) {
					const k = f.fixed[o] ? f.has[o] : lay[o];
					if (k) any++;
					if (k <= 0) continue;
					const wait = k === f.has[o] ? f.wait[o] : f.fresh[k];
					count[k]++;
					if (wait < first[k]) first[k] = wait;
					if (wait > last[k]) last[k] = wait;
				}
				if (!any) { if (lonely >= 0) rate[lonely] += 0.002; return; }
				// Common sprouts get in the way of rare ones, above all on wood chips, where the last of three sprouts stays.
				for (let k = 1; k < n; k++) if (count[k]) calm *= (1 - f.common[0][k] * f.shares[k]) * (count[k] > 1 ? 1 - f.common[1][k] * f.shares[k] : 1);
				const luck = (1 + calm) / 2 * (chips ? 1 + calm + calm * calm : 1);
				for (const way of f.ways) {
					const odds = way.odds[count[way.a] * 9 + count[way.b]];
					if (!odds) continue;
					const wait = Math.max(way.na > 1 ? last[way.a] : first[way.a], way.b ? (way.nb > 1 ? last[way.b] : first[way.b]) : 0);
					rate[way.g] += odds * luck * later[Math.min(1999, Math.floor(wait))];
				}
			}

			return lay => {
				let cost = 0, bill = 0, moved = 0, drain = 0, value = 0;
				for (const t of f.free) {
					const k = lay[t];
					if (k > 0) drain += f.upkeep[k];
					if (k === f.has[t]) continue;
					if (f.has[t]) moved += f.dearest[t];
					if (k <= 0) continue;
					cost += f.price[k];
					if (!f.stays[k]) bill += f.price[k];
					else if (f.price[k] > f.reach) return -9;  // the ones that stay for good can be bought one by one
				}
				if (bill > f.limit) return -bill / f.limit;
				rate.fill(0);
				for (const t of f.free) {
					if (!lay[t]) seedling(lay, t);
					else if (lay[t] === f.weed) for (const g of weeds) rate[g] += 0.0125;
				}
				const rush = PATIENCE + Math.max(0, drain - earned) / Math.max(purse, 1);  // the purse may run dry first
				for (let g = 0; g < f.goals.length; g++) value += f.goals[g].weight * rate[g] / (rate[g] + rush);
				return value - 0.0007 * f.goals.length * cost / hour - 0.002 * moved;
			};
		}

		/** Layouts to start from: rows, wide bands for plants that need many neighbours, and rings. */
		function ideas(f, offer) {
			const draw = (flip, paint) => TILES.map(t => f.fixed[t] ? f.has[t] : flip ? paint(Y(t), X(t)) : paint(X(t), Y(t)));
			offer(f.has.slice());
			offer(TILES.map(t => f.fixed[t] ? f.has[t] : 0));
			for (const way of f.ways) for (const flip of [false, true]) {
				if (way.na < 3) for (let o = 0; o < 3; o++) offer(draw(flip, (x, y) => y % 3 === o ? (x % 2 && way.b) || way.a : 0));
				else if (way.na < 8) for (let o = 0; o < 4; o++) for (let wide = 3; wide <= 6; wide++) for (let from = 0; from + wide <= 6; from++) for (const rows of [2, 3])
					offer(draw(flip, (x, y) => x < from || x >= from + wide ? 0 : y === o || (rows === 3 && y === o + 4) ? way.a : y === o + 2 ? way.b || way.a : 0));
				else if (!flip) rings(f, way.a, offer);
			}
		}

		/** One or more empty tiles, each with the same plant all around it. */
		function rings(f, kind, offer) {
			const hearts = f.free.filter(t => f.near[t].length === 8 && f.near[t].every(o => !f.fixed[o] || f.has[o] === kind));
			for (const start of hearts) {
				const chosen = [start];
				for (const t of [start, ...hearts]) {
					if (t !== start && chosen.some(o => AROUND[o].includes(t) || o === t)) continue;
					if (t !== start) chosen.push(t);
					offer(TILES.map(o => f.fixed[o] ? f.has[o] : chosen.includes(o) ? 0 : chosen.some(c => f.near[c].includes(o)) ? kind : 0));
				}
			}
		}

		function startSearch(plot, goals) {
			const f = survey(plot, goals), worth = makeWorth(f);
			const s = { f: f, worth: worth, best: null, bestWorth: -Infinity, lay: null, now: 0, left: STEPS };
			ideas(f, lay => {
				let bill = 0;
				const cut = lay.map((k, t) => {  // what the purse can pay, from the top
					if (f.fixed[t] || k <= 0 || k === f.has[t] || f.stays[k]) return k;
					bill += f.price[k];
					return bill > f.limit ? 0 : k;
				});
				for (const it of [lay, cut]) { const w = worth(it); if (w > s.bestWorth) { s.bestWorth = w; s.best = it; } }
			});
			s.lay = s.best.slice();
			s.now = s.bestWorth;
			return s;
		}

		/** Improves the layout for a few milliseconds by trying small changes, at first boldly. True when it is done. */
		function improve(s, milliseconds) {
			const end = performance.now() + milliseconds, f = s.f, any = n => Math.floor(Math.random() * n);
			while (f.free.length && s.left > 0 && performance.now() < end) {
				const heat = 0.05 * Math.pow(0.02, 1 - s.left / STEPS);
				for (let i = 0; i < 100; i++) {
					const t = f.free[any(f.free.length)], k = any(f.kinds.length), was = s.lay[t];
					if (k === was) continue;
					s.lay[t] = k;
					const w = s.worth(s.lay);
					if (w < s.now && Math.random() >= Math.exp((w - s.now) / heat)) { s.lay[t] = was; continue; }
					s.now = w;
					if (w > s.bestWorth) { s.bestWorth = w; s.best = s.lay.slice(); }
				}
				s.left -= 100;
			}
			if (f.free.length && s.left > 0) return false;
			for (const t of f.free.concat(f.free)) if (s.best[t] > 0) {  // leave out what doesn't help
				const was = s.best[t];
				s.best[t] = 0;
				const w = s.worth(s.best);
				if (w >= s.bestWorth - 1e-9) s.bestWorth = w; else s.best[t] = was;
			}
			return true;
		}

		/** Turns the layout that was found into a plan: what grows where, and who needs whom. */
		function adopt(s) {
			const f = s.f, tiles = TILES.map(t => f.fixed[t] || s.best[t] <= 0 ? null : f.kinds[s.best[t]]);
			const at = (t, k) => f.near[t].filter(o => (f.fixed[o] ? f.has[o] : s.best[o]) === k).length;
			const mates = new Map(), pairs = new Set(), aims = new Set();
			const befriend = (a, b) => mates.set(a, (mates.get(a) || new Set()).add(b));
			for (const way of f.ways) {
				if (!f.free.some(t => !s.best[t] && at(t, way.a) >= way.na && (!way.b || at(t, way.b) >= way.nb))) continue;
				const a = f.kinds[way.a], b = f.kinds[way.b] || a;
				befriend(a, b);
				befriend(b, a);
				if (together(way, a)) pairs.add(a);
				aims.add(f.goals[way.g].child);
			}
			if (tiles.some(kind => kind && kind.weed)) f.goals.filter(goal => goal.weeds).forEach(goal => aims.add(goal.child));
			const names = [...aims].map(key => M.plants[key].name);
			return { goal: 'seeds', tiles: tiles, mates: mates, pairs: pairs, about: names.length ? 'to grow ' + some(names, 3) : '' };
		}

		// ---- Goals

		/** What a seed costs when no buff is running. */
		function price(kind) {
			if (!M.getCost(kind)) return 0;
			return Math.max(kind.costM, income() * kind.cost * 60) * (Game.HasAchiev('Seedless to nay') ? 0.95 : 1);
		}

		/** The best number of tiles for a crop, and what it earns a minute when it is picked in a Frenzy. */
		function profit(kind, now) {
			const [minutes, share] = PAYS[kind.key], frenzy = now - boomAt < 40 * MINUTE, cost = price(kind), room = open().length;
			const time = ripening(kind) * (M.parent.amount >= M.soils.fertilizer.req ? 3 : 5) + (frenzy ? 10 : 0);
			const best = { kind: kind, tiles: 0, earns: 0 };
			for (let n = 1; n <= room; n++) {
				const bank = Game.cookies - Math.min(n * cost, purse);  // sowing leaves less in the bank, and a harvest pays a share of that
				const earns = n * (Math.min(share * bank, minutes * 60 * income() * (frenzy ? 7 : 1)) - 1.1 * cost) / time;
				if (earns > best.earns) { best.tiles = n; best.earns = earns; }
			}
			return best;
		}

		const plantable = key => known(key) && M.plants[key].plantable;
		const lacking = name => !!Game.Upgrades[name] && !Game.HasUnlocked(name) && !Game.Has(name);

		// A few ferns are enough, because each of them keeps golden cookies away.
		const fieldOf = key => key === 'drowsyfern' ? 4 : 36;

		/** Growth ticks until a plant should have dropped its upgrade: the field takes time, and so does paying for the seeds. */
		function wait(key) {
			const kind = M.plants[key], harvests = 1 / DROPS[key][1], tiles = Math.min(open().length, fieldOf(key));
			return Math.max(ripening(kind) * harvests / tiles, (price(kind) * harvests - purse) / (wages * M.stepT));
		}

		/** What the field is for right now: one crop everywhere, or a search for seeds. */
		function aim(plot, now) {
			const wish = values.auto_garden_goal, sought = hunts(plot), lookFor = { goal: 'seeds', hunts: sought };
			const young = plot.filter(plant => plant && !plant.kind.unlocked);
			if (wish === 'seeds' && sought.length) return lookFor;
			if (wish === 'seeds' && young.length && young.every(plant => until(plant) < 50)) return { goal: 'seeds', hunts: null };  // it won't be long
			if (wish === 'golden') {
				if (plantable('clover')) return { goal: 'golden', kind: M.plants.clover, tiles: 36, about: 'for more golden cookies' };
				if (sought.length) return lookFor;  // clover has to be found first
			}
			if (wish === 'drops') {
				const left = Object.keys(DROPS).filter(key => M.plants[key] && lacking(DROPS[key][0]));
				const next = left.filter(plantable).sort((a, b) => wait(a) - wait(b))[0];
				if (!left.includes(seeking) || !plantable(seeking)) seeking = next || '';
				if (seeking) return { goal: 'drops', kind: M.plants[seeking], tiles: fieldOf(seeking), about: 'to find ' + Game.Upgrades[DROPS[seeking][0]].dname };
				if (left.length && sought.length) return lookFor;
			}
			const crop = Object.keys(PAYS).filter(plantable).map(key => profit(M.plants[key], now)).sort((a, b) => b.earns - a.earns)[0];
			if (crop && crop.tiles) return { goal: 'income', kind: crop.kind, tiles: crop.tiles, about: 'to sell them in a Frenzy' };
			return { goal: 'income', kind: M.plants.bakerWheat, tiles: 36, about: 'for a little more baking' };
		}

		/** A plan with one crop. Wheat fills the rest of the field and seeds itself. */
		function fieldOfOne(next) {
			const row = open(), wheat = M.plants.bakerWheat, tiles = TILES.map(t => row.indexOf(t) < next.tiles ? next.kind : wheat);
			const filler = next.goal === 'drops' && next.kind === wheat ? null : wheat;
			return { goal: next.goal, tiles: tiles, mates: new Map(), pairs: new Set(), about: next.about, seedsItself: filler };
		}

		/** Makes a new plan when something has changed. True while it is looking for one. */
		function rethink(plot, now) {
			const next = aim(plot, now), what = next.hunts ? next.hunts.map(goal => goal.child).sort() : next.kind ? [next.kind.key] : [];
			const text = [next.goal, what, open().length, theirs.filter(t => t).length].join('/');
			const long = plan && plan.goal === 'seeds' && plan.tiles.some(kind => kind && kind.immortal);  // it takes days to buy and to grow
			if (plan && text === planned && now - plannedAt < (long ? 48 : 4) * HOUR && purse < 2.5 * planPurse) return false;
			planned = text;
			plannedAt = now;
			planPurse = Math.max(purse, 1);
			if (next.hunts) {
				search = startSearch(plot, next.hunts);
				return true;
			}
			if (!next.kind) {  // leave everything as it is until the new plants are ripe
				plan = { goal: next.goal, tiles: plot.map(plant => plant && plant.kind), mates: new Map(), pairs: new Set(), about: '', resting: true };
				return false;
			}
			news = true;
			plan = fieldOfOne(next);
			return false;
		}

		/** The search is over: follow what it found, or grow wheat while the purse fills up. */
		function follow(plot) {
			const before = plan, hopeless = search.bestWorth < 0.001;  // an empty field can be a good plan too: that is where weeds come up
			plan = adopt(search);
			search = null;
			if (hopeless && !plot.some(plant => plant && !plant.kind.unlocked)) {
				once(purse > atHand() ? 'The seeds that could bring something new cost too much for your bank, so it grows wheat'
					: 'Saves up for the next seeds and grows wheat meanwhile');
				plan = fieldOfOne({ goal: 'income', kind: M.plants.bakerWheat, tiles: 36, about: 'while it saves up' });
			}
			news = news || !before || before.about !== plan.about;
		}

		// ---- Money

		/** The purse for seeds starts with a share of the bank, gets the same share of all that is baked, and holds a day's worth. */
		function fillPurse(now) {
			const share = values.auto_garden_budget / 100, made = Math.max(0, Game.cookiesEarned - baked);
			baked = Game.cookiesEarned;
			const most = share * Game.cookies + Math.max(wages, share * income()) * DAY / SECOND;
			purse = Math.min(most, purse === null ? share * (Game.cookies + 3600 * income()) : purse + share * made);
			if (!wagesFrom) wages = share * income();
			else if (now - wagesFrom.at < 10 * MINUTE) return;
			else wages = Math.max(share * (baked - wagesFrom.baked) / (now - wagesFrom.at) * SECOND, share * income() / 5);
			wagesFrom = { at: now, baked: baked };
		}

		/** What may leave the bank at once: half of it, or all of it while it holds less than an hour of baking. */
		const spare = () => Math.max(Game.cookies / 2, Math.min(Game.cookies, 3600 * income()));
		const atHand = () => Math.min(purse, spare());

		/** Seeds cost up to seven times as much in a Frenzy. Short buffs are waited out. */
		function dear() {
			const up = boost();
			if (up <= 1.01) return false;
			const short = Object.values(Game.buffs).some(b => b && (b.multCpS || 1) > 1 && b.time / Game.fps < 600);
			return short || up > 1.6;
		}

		// ---- Work, one small job at a time

		/** The game shows its little messages at the mouse. This puts them at the tile, or out of sight when the garden is closed. */
		function onTile(t, act) {
			const mouse = [Game.mouseX, Game.mouseY], tile = l('gardenTile-' + X(t) + '-' + Y(t)), box = tile && tile.getBounds();
			const seen = box && box.right > box.left, top = typeof TopBarOffset === 'number' ? TopBarOffset : 0;
			Game.mouseX = seen ? (box.left + box.right) / 2 : -500;
			Game.mouseY = seen ? (box.top + box.bottom) / 2 - top : -500;
			try { quietly(M, act); } finally { [Game.mouseX, Game.mouseY] = mouse; }
		}

		const log = () => did = did || { sown: new Map(), picked: new Map(), soil: '', gain: 0 };
		const add = (counts, kind) => counts.set(kind, (counts.get(kind) || 0) + 1);

		function pick(t, plant) {
			const before = Game.cookies, drop = DROPS[plant.kind.key], fresh = !plant.kind.unlocked, hoped = drop && lacking(drop[0]);
			onTile(t, () => M.harvest(X(t), Y(t)));
			const gain = Math.max(0, Game.cookies - before);
			if (ripe(plant)) add(log().picked, plant.kind); else log();
			did.gain += gain;
			if (gain > 10 * 60 * income()) news = true;
			purse += gain;
			baked = Game.cookiesEarned;
			touched(t);
			if (fresh && plant.kind.unlocked) {
				say('garden', 'New seed: ' + plant.kind.name + '. That makes ' + M.plantsUnlockedN + ' of ' + M.plantsN);
				step = 0;  // time for another plan
			}
			if (hoped && !lacking(drop[0])) say('garden', plant.kind.name + ' dropped an upgrade: ' + Game.Upgrades[drop[0]].dname);
			return true;
		}

		function sow(t, kind) {
			const before = Game.cookies;
			onTile(t, () => M.useTool(kind.id, X(t), Y(t)));
			M.toCompute = true;
			purse -= before - Game.cookies;
			if (before === Game.cookies && M.plot[Y(t)][X(t)][0] !== kind.id + 1) return false;
			add(log().sown, kind);
			touched(t);
			return true;
		}

		/** Whatever is on this tile now is ours. */
		function touched(t) {
			seen[t] = M.plot[Y(t)][X(t)].slice();
			theirs[t] = false;
		}

		/** A new plant that has ripened is picked at once, wherever it grows, because that keeps its seed for good. */
		function saveSeed(plot) {
			const t = TILES.find(t => plot[t] && !plot[t].kind.unlocked && ripe(plot[t]));
			return t !== undefined && pick(t, plot[t]);
		}

		/** Weeds and moulds that spread are taken away from beside a young new plant. */
		function guardSeedlings(plot) {
			for (const t of TILES) {
				if (!plot[t] || plot[t].kind.unlocked || plot[t].kind.noContam) continue;
				const o = BESIDE[t].find(o => plot[o] && plot[o].kind.contam && plot[o].kind.unlocked && plot[o].kind !== plot[t].kind && mayTouch(o));
				if (o === undefined) continue;
				plan.tiles[o] = null;
				return pick(o, plot[o]);
			}
			return false;
		}

		/** Whether a plant that stands where it should is due to be picked. */
		function isDue(plant, now) {
			const pays = !!PAYS[plant.kind.key], last = fading(plant);
			if (plan.goal === 'seeds') return last && (pays || !!plant.kind.weed);
			if (plan.goal === 'drops') return ripe(plant);
			if (plan.goal === 'income' && pays) return ripe(plant) && (last || boost() >= 5);
			return last && M.nextStep - now < 20 * SECOND;  // until then it still helps
		}

		/** Plants that have to be ripe together leave together, as soon as the first of them fades. */
		function clearPairs(plot) {
			for (const kind of plan.pairs) {
				const own = TILES.filter(t => plan.tiles[t] === kind), there = own.filter(t => plot[t] && plot[t].kind === kind && mayTouch(t));
				if (there.some(t => fading(plot[t])) || (there.length < own.length && there.some(t => ripe(plot[t])))) return pick(there[0], plot[there[0]]);
			}
			return false;
		}

		function clear(plot, now) {
			const spores = plan.goal === 'seeds' && known('meddleweed') && MOULDS.some(key => !known(key));
			const t = open().find(t => {
				const plant = plot[t];
				if (!plant || !plant.kind.unlocked || !mayTouch(t)) return false;
				if (plant.kind.weed && spores) return fading(plant);  // old weeds may leave spores behind
				const stays = plan.goal !== 'seeds' && !!PAYS[plant.kind.key];  // an older crop may still ripen
				return (plant.kind !== plan.tiles[t] && !stays) || isDue(plant, now);
			});
			return t !== undefined && pick(t, plot[t]);
		}

		/** Growth ticks until a partner of this plant is ripe. */
		function partnerIn(kind, plot) {
			const mates = plan.mates.get(kind);
			let soonest = Infinity;
			if (mates) for (const mate of mates) {
				soonest = Math.min(soonest, ripening(mate));
				for (const t of TILES) if (plot[t] && plot[t].kind === mate && plan.tiles[t] === mate) soonest = Math.min(soonest, until(plot[t]));
			}
			return soonest;
		}

		/** Whether now is the time for this plant: when it would be ripe together with a partner. */
		function isTimely(t, plot) {
			const kind = plan.tiles[t], mates = plan.mates.get(kind);
			if (plan.pairs.has(kind)) return !TILES.some(o => plan.tiles[o] === kind && plot[o] && plot[o].kind === kind && plot[o].age > 15);
			if (plan.seedsItself === kind) return AROUND[t].filter(o => plot[o] && plot[o].kind === kind).length < 2;
			return !mates || mates.has(kind) || partnerIn(kind, plot) <= ripening(kind) + 0.5;
		}

		function plantNext(plot) {
			if (plan.resting || dear()) return false;
			const money = atHand(), gaps = open().filter(t => !plot[t] && plan.tiles[t] && plan.tiles[t].unlocked), now = gaps.filter(t => isTimely(t, plot));
			if (!now.length) return false;
			const cost = t => M.getCost(plan.tiles[t]), bill = tiles => tiles.reduce((sum, t) => sum + cost(t), 0);
			if (plan.goal !== 'seeds') return cost(now[0]) <= money && sow(now[0], plan.tiles[now[0]]);
			const forGood = now.find(t => plan.tiles[t].immortal);
			if (forGood !== undefined) return cost(forGood) <= money && sow(forGood, plan.tiles[forGood]);
			// A plan is only begun when the purse can pay for all of it by the time it is needed. Half a plan grows nothing.
			const begun = open().some(t => plot[t] && plot[t].kind === plan.tiles[t] && !plot[t].kind.immortal && !plan.pairs.has(plot[t].kind));
			const later = wages * M.stepT * 0.7 * Math.max(...now.map(t => ripening(plan.tiles[t])));
			if (!begun && bill(gaps.filter(t => !plan.tiles[t].immortal)) > money + later) return false;
			if (bill(now.filter(t => plan.pairs.has(plan.tiles[t]))) > money) return false;
			now.sort((a, b) => partnerIn(plan.tiles[a], plot) - partnerIn(plan.tiles[b], plot));
			return cost(now[0]) <= money && sow(now[0], plan.tiles[now[0]]);
		}

		// ---- Soil

		/** Whether a new plant could sprout right now. */
		function couldSprout(plot) {
			const near = (t, key) => AROUND[t].filter(o => plot[o] && plot[o].kind.key === key && ripe(plot[o])).length, tiles = open();
			return ways.some(way => !known(way.child) && !plot.some(plant => plant && plant.kind.key === way.child)
				&& tiles.some(t => !plot[t] && near(t, way.a) >= way.na && (!way.b || near(t, way.b) >= way.nb)));
		}

		/** Wood chips when something may sprout, clay when plants help by standing there, and otherwise what grows fastest. */
		function bestSoil(plot) {
			if (plan.goal === 'seeds') return couldSprout(plot) && known('meddleweed') ? ['woodchips', 'fertilizer', 'dirt'] : ['fertilizer', 'dirt'];  // no weeds on chips
			const plants = plot.filter(plant => plant), young = plants.filter(plant => !ripe(plant)).length;
			if (plants.some(plant => !plant.kind.unlocked)) return ['fertilizer', 'dirt'];
			const passive = plan.goal === 'golden' || (plan.goal === 'income' && !plan.tiles.some(kind => kind && PAYS[kind.key]));
			return passive && young <= plants.length * 0.6 ? ['clay', 'dirt'] : ['fertilizer', 'dirt'];
		}

		function changeSoil(plot) {
			if (values.auto_garden_soil || !plan || M.nextSoil > Date.now()) return;
			const soil = bestSoil(plot).map(key => M.soils[key]).find(soil => soil && M.parent.amount >= soil.req);
			if (!soil || soil.id === M.soil) return;
			quietly(M, () => button('gardenSoil-' + soil.id));
			if (M.soil !== soil.id) return;
			log().soil = soil.name;
		}

		// ---- Keeping it going

		/** One line about what was done. A new plan gets it at once, the daily work every half hour, and weeding alone never. */
		function report(now) {
			if (!did || !(did.sown.size || did.picked.size || did.soil)) return;
			if (!news && now - reportedAt < 30 * MINUTE) return;
			news = false;
			reportedAt = now;
			const amounts = counts => some([...counts].map(([kind, n]) => n + ' ' + kind.name), 3), parts = [];
			if (did.picked.size) parts.push('Picked ' + amounts(did.picked) + (did.gain > 60 * income() ? ' for ' + lasting(did.gain) : ''));
			if (did.sown.size) parts.push('Planted ' + amounts(did.sown) + (plan && plan.about ? ' ' + plan.about : ''));
			if (did.soil) parts.push('Changed the soil to ' + did.soil);
			const line = parts.join('. ');
			(line.length > 180 ? parts : [line]).forEach(text => say('garden', text));  // the log cuts long lines
			did = null;
		}

		function once(text) {
			if (told !== text) say('garden', text);
			told = text;
		}

		function tick(now) {
			if (now < nextLook) return;
			M = minigame('Farm');
			nextLook = now + 120;
			if (waysOf !== M.plants) {
				ways = readWays();
				waysOf = M.plants;
				return;
			}
			if (boost() >= 5) boomAt = now;
			notice();
			fillPurse(now);
			const plot = read();
			if (saveSeed(plot)) return;
			if (search) {
				if (improve(search, 4)) follow(plot);
				return;
			}
			if (M.nextStep !== step || !plan) {
				step = M.nextStep;
				if (rethink(plot, now)) return;
			}
			if (guardSeedlings(plot) || clearPairs(plot) || clear(plot, now) || plantNext(plot)) return;
			if (M.plantsUnlockedN >= M.plantsN && values.auto_garden_goal === 'seeds')
				once('All ' + M.plantsN + ' seeds are found. Sacrificing the garden for 10 sugar lumps is up to you');
			changeSoil(plot);
			report(now);
			rememberOurs();
			nextLook = now + SECOND / 2;
		}

		/** Picks every ripe plant before an ascension throws it away. */
		function pickAll(even) {
			M = minigame('Farm');
			if (!M) return 0;
			if (!seen) notice();
			let picked = 0;
			read().forEach((plant, t) => { if (plant && ripe(plant) && (even || mayTouch(t) || !plant.kind.unlocked) && pick(t, plant)) picked++; });
			did = null;
			return picked;
		}

		/** Look at the plot with fresh eyes: the player may have done anything with it. */
		function lookAgain() {
			seen = plan = search = did = null;
			theirs = [];
			step = nextLook = 0;
		}

		function newBudget() {
			purse = null;
			plan = null;
		}

		function forget() {
			lookAgain();
			purse = wagesFrom = null;
			boomAt = 0;
			seeking = told = '';
		}

		/** Whether the player's own plants stand on every tile, just as they did at the last look. */
		const isFull = () => !!seen && !values.auto_garden_mine && open().every(t => theirs[t] && M.plot[Y(t)][X(t)][0] === seen[t][0]);

		function reason() {
			const why = missing('Farm', 'farm', 'garden');
			if (why) return why;
			M = Game.Objects.Farm.minigame;
			if (M.freeze) return 'The garden is frozen, and that is up to you';
			return isFull() ? 'Your own plants fill the garden, and they are left alone' : '';
		}

		return { tick: tick, hurry: () => { nextLook = 0; }, forget: forget, lookAgain: lookAgain, newBudget: newBudget, reason: reason, pickAll: pickAll };
	}

	// ---- Stock market

	function makeMarket() {
		const CHEAP = 4.8;  // dollars: below this a price is caught by the game and can only go up
		let seen = '', nextLook = 0, startedAt = 0, bills = [], closing = false;
		let paid = new Map();  // what the units we hold cost, in dollars

		const unit = () => Game.cookiesPsRawHighest;  // the game's dollar: a second of your best raw baking
		const fee = M => 0.2 * Math.pow(0.95, M.brokers);
		const nameOf = good => good.name.replace('%1', Game.bakeryName);
		const dollars = n => '$' + (Math.round(n * 100) / 100).toFixed(2);
		const worth = M => M.goodsById.reduce((sum, good) => sum + good.stock * M.getGoodPrice(good), 0) * unit();

		/** What the price gained per minute lately, by the graph. The newest minutes count most. */
		function trend(good) {
			let speed = 0;
			for (let i = good.vals.length - 2; i >= 0; i--) speed += (good.vals[i] - good.vals[i + 1] - speed) / 4;
			return speed;
		}

		/** What the next minute should bring: the trend, a hundredth of the way to the usual price, and the lid on high prices. */
		function outlook(M, good) {
			const price = M.getGoodPrice(good), lid = 100 + 3 * (M.parent.level - 1);
			return trend(good) + (M.getRestingVal(good.id) - price) / 100 - Math.max(0, price - lid) / 100;
		}

		/** Buying has to earn back the brokers' fee, so it takes more to buy than to go on holding. */
		const isBuy = (M, good) => M.getGoodPrice(good) < CHEAP || outlook(M, good) > 0.3 + M.getGoodPrice(good) * fee(M) / 10;
		const isSale = (M, good) => M.getGoodPrice(good) >= CHEAP && outlook(M, good) < -0.43 - M.getGoodPrice(good) * fee(M) / 25;

		function sell(M, goods) {
			const sold = [];
			let gain = 0;
			for (const good of goods) {
				const n = good.stock, price = M.getGoodPrice(good), cost = paid.get(good.id) || n * good.prev * (1 + fee(M));
				if (!quietly(M, () => M.sellGood(good.id, n))) continue;
				gain += n * price - cost;
				paid.delete(good.id);
				sold.push(n + ' ' + nameOf(good) + ' at ' + dollars(price));
			}
			if (sold.length) say('stocks', 'Sold ' + some(sold, 3) + (Math.abs(gain) < 60 ? '' : ', ' + lasting(Math.abs(gain) * unit()) + (gain > 0 ? ' more than they cost' : ' less than they cost')));
			return sold.length;
		}

		function buy(M, goods, now) {
			const each = good => M.getGoodPrice(good) * (1 + fee(M)) * unit(), held = worth(M), bought = [];
			let left = values.auto_market_budget / 100 * (Game.cookies + held) - held;
			for (const good of goods) {
				let n = Math.min(M.getGoodMaxStock(good) - good.stock, Math.floor(Math.min(left, Game.cookies) / each(good)));
				if (n === 10000) n--;  // the game takes this number for "as many as possible"
				if (!(n > 0)) continue;
				const price = M.getGoodPrice(good), before = Game.cookies;
				if (!quietly(M, () => M.buyGood(good.id, n))) continue;
				left -= before - Game.cookies;
				paid.set(good.id, (paid.get(good.id) || (good.stock - n) * good.prev) + n * price * (1 + fee(M)));
				bills.push({ at: now, sum: n * price });
				bought.push(n + ' ' + nameOf(good) + ' at ' + dollars(price));
			}
			if (bought.length) say('stocks', 'Bought ' + some(bought, 3));
		}

		/** A broker costs 1200 dollars and saves a twentieth of the fees, until the next ascension. */
		function hire(M, now) {
			bills = bills.filter(one => now - one.at < DAY);
			const share = values.auto_market_budget / 100, days = Math.min(DAY, Math.max(now - startedAt, DAY / 4)) / DAY;
			const bought = bills.reduce((sum, one) => sum + one.sum, 0) / days, before = M.brokers;  // dollars a day
			for (let i = 0; i < 10 && M.brokers < M.getMaxBrokers() && M.getBrokerPrice() <= share * Game.cookies && bought * fee(M) * 0.05 * 2 > 1200; i++) quietly(M, () => button('bankBrokersBuy'));
			const hired = M.brokers - before;
			if (hired > 0) say('stocks', 'Hired ' + (hired > 1 ? hired + ' brokers' : 'a broker') + ', so the fee is down to ' + (fee(M) * 100).toFixed(1) + '%');
		}

		function tick(now) {
			if (now < nextLook) return;
			nextLook = now + SECOND;
			const M = minigame('Bank'), prices = M.goodsById.map(good => good.val).join();
			if (prices === seen) return;  // the prices change once a minute
			seen = prices;
			startedAt = startedAt || now;
			const goods = M.goodsById.filter(good => good.active);
			if (closing) return sellAll();
			if (now < marketRests) return;
			sell(M, goods.filter(good => good.stock > 0 && good.last !== 1 && isSale(M, good)));
			const wanted = goods.filter(good => good.last !== 2 && good.stock < M.getGoodMaxStock(good) && isBuy(M, good));
			wanted.sort((a, b) => outlook(M, b) / M.getGoodPrice(b) - outlook(M, a) / M.getGoodPrice(a));  // the most for every cookie
			buy(M, wanted, now);
			if (values.auto_brokers) hire(M, now);
		}

		/** Sells everything. What was bought this minute can only be sold in the next one. */
		function sellAll() {
			const M = minigame('Bank');
			if (!M) return 0;
			const sold = sell(M, M.goodsById.filter(good => good.stock > 0 && good.last !== 1));
			closing = M.goodsById.some(good => good.stock > 0);
			return sold;
		}

		function forget() {
			seen = '';
			nextLook = startedAt = 0;
			bills = [];
			paid = new Map();
			closing = false;
		}

		const hasStocks = () => minigame('Bank').goodsById.some(good => good.stock > 0);
		return { tick: tick, hurry: () => { nextLook = 0; }, forget: forget, reason: () => missing('Bank', 'bank', 'stock market'), sellAll: sellAll, hasStocks: hasStocks, isClosing: () => closing,
			letBe: () => { closing = false; } };
	}

	// ---- Grimoire

	function makeGrimoire() {
		const SPELLS = { fate: 'hand of fate', goods: 'conjure baked goods', time: 'stretch time', building: 'spontaneous edifice', wrinkler: 'resurrect abomination' };
		let nextLook = 0;

		const golden = () => (Game.shimmerTypes.golden && Game.shimmerTypes.golden.n) || 0;
		const veiled = () => Game.Has('Shimmering veil') && (Game.Has('Shimmering veil [off]') || !Game.Has('Shimmering veil [on]'));
		const holobore = () => !!(Game.hasGod && Game.hasGod('asceticism'));

		/** Whether this spell can do any good right now, apart from the moment the player asked for. */
		function isUseful(spell, buffs) {
			// Each golden cookie on screen makes it fail more often, and during Dragonflight it never brings a Click frenzy.
			if (spell === 'fate') return !golden() && !Game.hasBuff('Dragonflight') && !veiled() && !holobore();
			if (spell === 'goods') return !badBuffs();
			if (spell === 'time') return buffs.count > 0 && !badBuffs();
			if (spell === 'wrinkler') return Game.elderWrath > 0 && Game.wrinklers.filter(w => w.phase > 0).length < Game.getWrinklersMax();
			return Object.values(Game.Objects).some(it => it.amount > 0 && it.amount < 400 && it.getPrice() <= Game.cookies * 2);
		}

		function isMoment(M, cost, buffs) {
			const full = M.magic >= M.magicM;
			if (!full && (values.auto_spell_when === 'full' || M.magic - cost < values.auto_spell_keep / 100 * M.magicM)) return false;
			return values.auto_spell_when === 'full' || (buffs.count >= (values.auto_spell_when === 'two' ? 2 : 1) && buffs.left > 10);
		}

		function tick(now) {
			if (now < nextLook) return;
			nextLook = now + SECOND / 4;
			const M = minigame('Wizard tower'), key = values.auto_spell, spell = M.spells[SPELLS[key]], buffs = goodBuffs();
			if (!spell || !(M.magicM > 0)) return;
			const cost = M.getSpellCost(spell), had = Math.floor(M.magic);
			if (M.magic < cost || !isMoment(M, cost, buffs) || !isUseful(key, buffs)) return;
			if (M.getFailChance(spell) > 0.2) return;  // 15% is usual, as the spell's own description says
			const cast = M.castSpell(spell);  // not quietly, because a golden cookie should ring
			if (!M.parent.onMinigame) hideSparkles();
			nextLook = now + (cast ? 2 * SECOND : 5 * MINUTE);
			if (cast) say('magic', 'Cast ' + spell.name + (buffs.count ? ' during ' + list(buffs.names) : ' with a full meter') + ' for ' + cost + ' of ' + had + ' magic');
		}

		function reason() {
			const why = missing('Wizard tower', 'wizard tower', 'grimoire');
			if (why || values.auto_spell !== 'fate') return why;
			if (veiled()) return 'Waits, because a golden cookie would break your Shimmering veil';
			return holobore() ? 'Waits, because a golden cookie would drive Holobore away' : '';
		}

		return { tick: tick, hurry: () => { nextLook = 0; }, forget: () => { nextLook = 0; }, reason: reason };
	}

	// ---- Pantheon

	function makePantheon() {
		const SLOTS = ['diamond', 'ruby', 'jade'];
		let nextLook = 0, byHand = [false, false, false], seen = null, notes = [], power = 0;
		let met = new Set(), appeared = 0;  // the golden cookies that came by

		// ---- How the player bakes

		/** How much clicks, golden cookies and reindeer add to what the buildings bake, from what was seen in the last hour. */
		function habits(now) {
			const here = Game.shimmers.filter(shimmer => shimmer.type === 'golden' && shimmer.spawnLead);
			appeared += here.filter(shimmer => !met.has(shimmer)).length;
			met = new Set(here);
			notes = notes.filter(note => now - note.at < HOUR);
			if (!notes.length || now - notes[notes.length - 1].at > MINUTE) notes.push({
				at: now, golden: Game.goldenClicks, appeared: appeared, clicks: Game.cookieClicks, deer: Game.reindeerClicked
			});
			if (!goodBuffs().count) power = Game.computedMouseCps / Math.max(Game.cookiesPs, 1);  // what one click is worth
			const first = notes[0], hours = (now - first.at) / HOUR, enough = hours > 0.2, lucky = Game.Has('Get lucky');
			const golden = enough ? (Game.goldenClicks - first.golden) / hours  // before that, the whole run has to do
				: Game.goldenClicksLocal / Math.max((now - Game.startDate) / HOUR, 0.1);
			const clicks = enough ? Math.min((Game.cookieClicks - first.clicks) / hours / 3600, 50) * power : 0;
			const deer = enough ? (Game.reindeerClicked - first.deer) / hours * (Game.Has('Ho ho ho-flavored frosting') ? 2 : 1) / 60 : 0;
			const minutes = (lucky ? 15 : 8) + clicks * (lucky ? 11 : 5.5);  // what a golden cookie pays: one in thirty multiplies clicks by 777
			return { golden: golden * minutes / 60, clicks: clicks, deer: deer, caught: !enough || golden > 0, missed: golden > 0 ? 0 : appeared - first.appeared };
		}

		/** What counts for the chosen style. Holobore needs proof that nobody clicks golden cookies: he would keep the bot from it. */
		function style(now) {
			const seen = habits(now), wish = values.auto_spirits_style;
			if (wish === 'idle') return Object.assign(seen, { golden: 0, clicks: 0 });
			if (wish === 'active') return Object.assign(seen, { golden: Math.max(seen.golden, 1), clicks: Math.max(seen.clicks, 0.5), caught: true, active: true });
			return Object.assign(seen, { caught: seen.caught || seen.missed < 3 });
		}

		// ---- What the spirits do, as their descriptions say. Three numbers: in the diamond, ruby and jade slot.

		/** How much more everything bakes when milk is so much stronger, through all the kittens the player has. */
		function milk(stronger) {
			const kittens = {
				'Kitten helpers': 0.1, 'Kitten workers': 0.125, 'Kitten engineers': 0.15, 'Kitten overseers': 0.175, 'Kitten managers': 0.2,
				'Kitten accountants': 0.2, 'Kitten specialists': 0.2, 'Kitten experts': 0.2, 'Kitten consultants': 0.2,
				'Kitten assistants to the regional manager': 0.175, 'Kitten marketeers': 0.15, 'Kitten analysts': 0.125, 'Kitten executives': 0.115,
				'Kitten admins': 0.11, 'Kitten strategists': 0.105, 'Kitten angels': 0.1, 'Fortune #103': 0.05
			};
			let more = 1;
			for (const name in kittens) if (Game.Has(name)) more *= (1 + Game.milkProgress * kittens[name] * stronger) / (1 + Game.milkProgress * kittens[name]);
			return more;
		}

		/** How much bakes when prestige counts for less. */
		function chips(part) {
			const bonus = Game.prestige * 0.01 * (Game.heavenlyPower || 1) * Game.GetHeavenlyMultiplier();
			const now = Game.hasGod('creation'), full = bonus / (now ? [0.7, 0.8, 0.9][now - 1] : 1);
			return (1 + full * part) / (1 + full);
		}

		/** Cyclius: up to 15% more or less, by the clock. This is the mean over the next hours, so it falls before he turns bad. */
		function ages(hours, now) {
			const bonus = at => 0.15 * Math.sin(at / 1000 / (3600 * hours) * Math.PI * 2), ahead = Math.min(3, hours / 4) * HOUR;
			return [0.1, 0.3, 0.5, 0.7, 0.9].reduce((sum, part) => sum + bonus(now + part * ahead) / 5, 0);
		}

		/** Cheaper buildings: prices grow by 15%, so 7% off buys half a building more of every kind. With many that is next to nothing. */
		function cheaper(percent) {
			const owned = Object.values(Game.Objects).filter(it => it.amount > 0), all = owned.reduce((sum, it) => sum + it.amount, 1);
			return 1 + Math.min(percent / (100 - percent), -Math.log(1 - percent / 100) / Math.log(1.15) * owned.length / all);
		}

		/** What each spirit multiplies in a slot: baking, golden cookies, clicks and reindeer. */
		function effects(you, now) {
			const all = {
				mother: [[milk(1.1), 1 / 1.15], [milk(1.05), 1 / 1.1], [milk(1.03), 1 / 1.05]],
				industry: [[1.1, 1 / 1.1], [1.06, 1 / 1.06], [1.03, 1 / 1.03]],
				labor: [[0.97, 1, 1.15], [0.98, 1, 1.1], [0.99, 1, 1.05]],
				decadence: [[0.93, 1.05], [0.95, 1.035], [0.98, 1.015]],
				creation: [[chips(0.7) * cheaper(7)], [chips(0.8) * cheaper(5)], [chips(0.9) * cheaper(2)]]
			};
			if (Game.season === 'fools') all.seasons = [[1, 1 / 0.955], [1, 1 / 0.97], [1, 1 / 0.985]];
			else if (Game.season) all.seasons = [[1, 1 / 0.97, 1, 1 / 0.9], [1, 1 / 0.98, 1, 1 / 0.95], [1, 1 / 0.99, 1, 1 / 0.97]];
			if (!you.caught) all.asceticism = [[1.15], [1.1], [1.05]];
			if (values.auto_spirits_ages) all.ages = [3, 12, 24].map(hours => [1 + ages(hours, now)]);
			return all;
		}

		const level = slot => Game.hasAura && Game.hasAura('Supreme Intellect') ? Math.max(0, slot - 1) : slot;

		/** All that is baked with these spirits, next to what the buildings alone would bake without any. */
		function total(who, all, you) {
			const by = [1, 1, 1, 1];
			who.forEach((name, slot) => (all[name] ? all[name][level(slot)] : []).forEach((times, i) => { by[i] *= times; }));
			return by[0] * (1 + you.golden * by[1] + you.clicks * by[2] + you.deer * by[3]);
		}

		/** The best three, leaving alone what the player has put in by hand. */
		function best(M, there, all, you) {
			const names = [...Object.keys(all).filter(name => M.gods[name]), ''];
			let found = there, most = total(there, all, you) * 1.0001;
			for (const a of names) for (const b of names) for (const c of names) {
				const who = [a, b, c].map((name, slot) => byHand[slot] ? there[slot] : name);
				if (who.some((name, i) => name && who.indexOf(name) !== i)) continue;
				const sum = total(who, all, you);
				if (sum > most) { most = sum; found = who; }
			}
			return found;
		}

		// ---- Moving them

		/** Drags a spirit with the game's own functions, as a mouse would. Slot -1 is back among the others. */
		function drag(M, god, slot) {
			const hovered = M.slotHovered;
			quietly(M, () => {
				M.dragGod(god);
				M.hoverSlot(slot);
				M.dropGod();
			});
			M.slotHovered = hovered;
		}

		/** Taking a spirit out is free, and version 2.053 trips over one that is dropped onto another. */
		function put(M, god, slot) {
			const there = M.slot[slot];
			if (god.slot === -1 && there !== -1) drag(M, M.godsById[there], -1);
			drag(M, god, slot);
			delete M.slot[-1];
		}

		const short = god => god.name.split(',')[0];
		const placed = M => [0, 1, 2].map(slot => M.slot[slot] === -1 ? '' : Object.keys(M.gods).find(name => M.gods[name].id === M.slot[slot]));

		function notice(there) {
			if (seen) there.forEach((name, slot) => { if (name !== seen[slot]) byHand[slot] = !!name; });
			seen = there;
		}

		function tick(now) {
			if (now < nextLook) return;
			nextLook = now + 5 * SECOND;
			const M = minigame('Temple');
			if (M.dragging) return;  // the player's hand is on one
			const there = placed(M), you = style(now), all = effects(you, now);
			notice(there);
			const want = best(M, there, all, you), before = total(there, all, you), without = slot => there.map((name, i) => i === slot ? '' : name);
			// Taking one out is free, so one that has turned bad goes at once.
			const takeOut = (slot, why) => {
				const god = M.gods[there[slot]];
				drag(M, god, -1);
				seen = placed(M);
				say('spirits', 'Took out ' + short(god) + ', ' + why);
			};
			const holobore = there.indexOf('asceticism');
			if (holobore >= 0 && you.active && !byHand[holobore]) return takeOut(holobore, 'who would leave with all your swaps at the next golden cookie');
			const bad = [0, 1, 2].find(slot => there[slot] && !byHand[slot] && total(without(slot), all, you) > before * (there[slot] === 'ages' ? 1 : 1.01));
			if (bad !== undefined) return takeOut(bad, there[bad] === 'ages' ? 'whose bonus is turning bad' : 'who costs more than he brings right now');
			const left = M.swaps - 1;
			if (left < values.auto_spirits_keep) return;
			// The last swaps come back slowly, after 4 and 16 hours, so they have to bring more.
			const moves = [0, 1, 2].filter(slot => want[slot] && want[slot] !== there[slot]).map(slot => {
				const rest = want.map((name, i) => i === slot ? there[slot] : name);
				return { slot: slot, gain: total(want, all, you) / total(rest, all, you) };
			}).sort((a, b) => b.gain - a.gain);
			if (!moves.length || total(want, all, you) < before * (1 + Math.max([0.04, 0.015, 0.0005][left], there[moves[0].slot] ? 0.02 : 0))) return;
			const slot = moves[0].slot, god = M.gods[want[slot]];
			put(M, god, slot);
			seen = placed(M);
			if (seen[slot] !== want[slot]) return;
			nextLook = now + 10 * SECOND;
			say('spirits', 'Put ' + short(god) + ' in the ' + SLOTS[slot] + ' slot, for about ' + ((total(seen, all, you) / before - 1) * 100).toFixed(1) + '% more cookies');
		}

		function forget() {
			seen = null;
			byHand = [false, false, false];
			notes = [];
			nextLook = 0;
		}

		return { tick: tick, hurry: () => { nextLook = 0; }, forget: forget, reason: () => missing('Temple', 'temple', 'pantheon') };
	}

	// ---- Running all of them

	const garden = makeGarden(), market = makeMarket(), grimoire = makeGrimoire(), pantheon = makePantheon();
	const helpers = [
		{ name: 'garden', it: garden, group: 'Garden', busy: () => values.auto_garden && Date.now() >= gardenRests, rest: 0, told: false },
		{ name: 'stock market', it: market, group: 'Stock market', busy: () => values.auto_market || market.isClosing(), rest: 0, told: false },
		{ name: 'grimoire', it: grimoire, group: 'Grimoire', busy: () => values.auto_spells, rest: 0, told: false },
		{ name: 'pantheon', it: pantheon, group: 'Pantheon', busy: () => values.auto_spirits, rest: 0, told: false }
	];
	let run = '', packed = false, lastTick = 0;

	/** The computer's clock was set back. What was planned for later would wait for just as long. */
	function moveBack(by) {
		gardenRests -= by;
		marketRests -= by;
		for (const helper of helpers) {
			helper.rest -= by;
			helper.it.hurry();
		}
	}

	/** One helper in trouble must not stop the others or the game. */
	function attempt(helper, job, otherwise) {
		try {
			return job();
		} catch (problem) {
			helper.rest = Date.now() + MINUTE;
			if (!helper.told) say('info', 'The ' + helper.name + ' helper ran into a problem and tries again in a minute: ' + (problem && problem.message || problem));
			helper.told = true;
			return otherwise;
		}
	}

	const playing = () => typeof Game !== 'undefined' && !!Game.ready && !Game.OnAscend && !(Game.ReincarnateTimer > 0);

	/** The run is ending for good: ripe plants would be thrown away, so they are picked while they still count. */
	function lastCall() {
		if (packed || !values.auto_garden) return;
		packed = true;
		const picked = attempt(helpers[0], () => garden.reason() ? 0 : garden.pickAll(false), 0);
		if (picked) say('garden', 'Picked ' + picked + (picked > 1 ? ' ripe plants' : ' ripe plant') + ' before you ascend');
	}

	function tick(now) {
		if (now < lastTick) moveBack(lastTick - now);
		lastTick = now;
		if (!awake || !playing()) return;
		if (Game.AscendTimer > 0) return lastCall();
		packed = false;
		if (run !== thisRun()) {  // another run or another save
			if (run) helpers.forEach(helper => helper.it.forget());
			run = thisRun();
			if (run !== restRun) gardenRests = marketRests = 0;
		}
		for (const helper of helpers) if (helper.busy() && now >= helper.rest) attempt(helper, () => { if (!helper.it.reason()) helper.it.tick(now); });
	}

	function apply(wish) {
		const before = Object.assign({}, values);
		awake = true;
		for (const id in off) values[id] = wish && wish[id] !== undefined ? wish[id] : off[id];
		if (values.auto_garden !== before.auto_garden || values.auto_garden_goal !== before.auto_garden_goal || values.auto_garden_mine !== before.auto_garden_mine) garden.lookAgain();
		if (values.auto_garden_budget !== before.auto_garden_budget) garden.newBudget();
		if (values.auto_spirits !== before.auto_spirits) pantheon.forget();
	}

	/** A quarter of an hour of peace, or less when another run begins. */
	function quarter() {
		restRun = run = thisRun();
		return Date.now() + 15 * MINUTE;
	}

	const ACTIONS = {
		auto_market_sell: () => {
			if (market.reason() || !market.hasStocks()) return false;
			market.sellAll();
			marketRests = quarter();
			return true;
		},
		auto_pack_up: () => {
			if (garden.reason() && market.reason()) return false;
			const picked = garden.reason() ? 0 : garden.pickAll(true);
			if (picked) say('garden', 'Picked ' + picked + (picked > 1 ? ' ripe plants' : ' ripe plant'));
			if (!market.reason()) market.sellAll();
			gardenRests = marketRests = quarter();
			say('info', 'Ready to ascend. The garden and the stock market rest for 15 minutes, or until the next run');
			return true;
		}
	};

	function act(id) {
		if (!awake || !ACTIONS[id] || !playing() || Game.AscendTimer > 0) return false;
		return !!attempt(id === 'auto_market_sell' ? helpers[1] : helpers[0], ACTIONS[id], false);
	}

	function unavailable() {
		const why = {};
		if (!playing()) return why;
		for (const helper of helpers) {
			const reason = attempt(helper, () => helper.it.reason(), '');
			if (reason) for (const item of catalogue) if (item.group === helper.group) why[item.id] = reason;
		}
		if (!values.auto_market && !why.auto_brokers) why.auto_brokers = 'Works while "Trade stocks" is on';
		if (!why.auto_market_sell && !attempt(helpers[1], market.hasStocks, true)) why.auto_market_sell = 'You have no stocks';
		if (why.auto_garden && why.auto_market) why.auto_pack_up = 'You have no garden and no stock market yet';
		return why;
	}

	/** Lets go of everything. Plants, stocks and spirits stay as they are, because they are the player's now. */
	function stop() {
		awake = false;
		garden.lookAgain();
	}

	/** The player paused. Stocks that couldn't be sold yet stay. */
	function drop() {
		if (!market.isClosing()) return;
		market.letBe();
		say('stocks', 'Stopped selling, so the rest of your stocks stay');
	}

	return { tier: 'autopilot', catalogue: catalogue, presets: presets, apply: apply, act: act, tick: tick, unavailable: unavailable, drop: drop, stop: stop };
}
