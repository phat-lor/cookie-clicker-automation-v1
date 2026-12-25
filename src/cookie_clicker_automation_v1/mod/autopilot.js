function makeAutopilot(tell, vault) {
	// Makes the big decisions a player normally makes, each only when the player has asked for it.
	// It uses the game's own actions and what the game shows on screen. It never looks at hidden values, such as
	// what a wrinkler has swallowed, and never works out a random result beforehand.

	const SECOND = 1000, MINUTE = 60 * SECOND, HOUR = 60 * MINUTE, DAY = 24 * HOUR;
	const option = (value, label) => ({ value: value, label: label });

	const catalogue = [
		{ id: 'auto_research', group: 'Grandmas', label: 'Research', type: 'choice', default: 'off',
			options: [option('off', 'Off'), option('calm', 'Until the elders would wake'), option('first', 'Up to the first stage'),
				option('second', 'Up to the second stage'), option('third', 'All of it')],
			help: 'Buys research up to this stage; once the elders wake, only the last research lets you calm them.' },
		{ id: 'auto_elders', group: 'Grandmas', label: 'Angry elders', type: 'choice', default: 'off',
			options: [option('off', 'Let them be'), option('pledge', 'Keep pledging'), option('covenant', 'Sign the covenant')],
			help: 'After all research, calms them for half an hour at a time, or for good for 5% of your cookies.' },
		{ id: 'auto_wrinklers', group: 'Grandmas', label: 'When to pop wrinklers', type: 'choice', default: 'off',
			options: [option('off', 'Leave them alone'), option('last', 'Only before it ascends'), option('fattest', 'The fattest, once an hour'),
				option('2', 'All, every 2 hours'), option('4', 'All, every 4 hours'), option('8', 'All, every 8 hours'), option('24', 'All, once a day')],
			help: 'In the Halloween season it pops them all, until every Halloween cookie is found.' },
		{ id: 'auto_pop_shiny', group: 'Grandmas', label: 'Pop shiny ones too', type: 'toggle', default: false,
			help: 'Otherwise they go on feeding until it ascends, because they pay three times as much.' },

		{ id: 'auto_seasons', group: 'Seasons', label: 'Work through the seasons', type: 'toggle', default: false,
			help: "Finds what each one hides: first Christmas, then Valentine's day, Halloween and Easter." },
		{ id: 'auto_season_home', group: 'Seasons', label: 'Then stay in', type: 'choice', default: 'christmas',
			options: [option('christmas', 'Christmas'), option('valentines', "Valentine's day"), option('halloween', 'Halloween'),
				option('easter', 'Easter'), option('fools', 'Business day'), option('none', 'No season')],
			help: 'Where to settle once everything is found; Christmas pays best, thanks to the reindeer.' },

		{ id: 'auto_dragon', group: 'Dragon', label: 'Raise the dragon', type: 'toggle', default: false,
			help: 'Trains it when the cost fits in the autopilot\'s share, and buys back the buildings that takes.' },
		{ id: 'auto_pet', group: 'Dragon', label: 'Pet the dragon', type: 'toggle', default: false,
			help: 'Pets it for a moment every quarter of an hour until it has dropped all four gifts.' },
		{ id: 'auto_auras', group: 'Dragon', label: 'Choose its auras', type: 'toggle', default: false,
			help: 'Picks what bakes most for the way you play now; a change costs one building, which is bought back.' },

		{ id: 'auto_lumps', group: 'Sugar lumps', label: 'Spend sugar lumps', type: 'toggle', default: false,
			help: 'Opens the minigames first, then farms to level 9, cursors to 12 and the rest to 10.' },
		{ id: 'auto_lump_keep', group: 'Sugar lumps', label: 'Lumps to keep', type: 'range', default: 0, min: 0, max: 200, step: 5, unit: 'lumps',
			help: 'Never spends below this, nor below 100 once you own Sugar baking, which rewards saving them.' },

		{ id: 'auto_ascend', group: 'Ascension', label: 'Ascend for me', type: 'choice', default: 'off',
			options: [option('off', 'Never'), option('gain', 'At the smallest gain'), option('double', 'When prestige doubles'),
				option('pace', 'When the run slows down')],
			help: 'Warns you two minutes before and stores a restore point; press Stop or pick Never to stay.' },
		{ id: 'auto_ascend_gain', group: 'Ascension', label: 'Smallest gain', type: 'choice', default: 365,
			options: [100, 365, 1000, 3000, 10000, 100000, 1000000, 10000000, 100000000].map(n => option(n, n.toLocaleString('en') + ' levels')),
			help: 'Never ascends for fewer new prestige levels than this; the first 365 buy a good set of upgrades.' },
		{ id: 'auto_heavenly', group: 'Ascension', label: 'Buy heavenly upgrades', type: 'toggle', default: false,
			help: 'Spends your chips in a good order and starts the next run; without this it waits up there for you.' },
		{ id: 'auto_slots', group: 'Ascension', label: 'Fill the permanent slots', type: 'toggle', default: false,
			help: 'Keeps the upgrades that did most and take longest to get again, mostly kittens.' },
		{ id: 'auto_egg', group: 'Ascension', label: 'Chocolate egg at the end', type: 'toggle', default: false,
			help: 'Right before it ascends, it sells all buildings and opens the egg for 5% of the bank.' },
		{ id: 'auto_sugar_frenzy', group: 'Ascension', label: 'Sugar frenzy at the end', type: 'toggle', default: false,
			help: 'Spends one lump to bake three times as much in the last hour before it ascends.' },
		{ id: 'auto_rebuild', group: 'Ascension', label: 'Rebuild quickly', type: 'toggle', default: false,
			help: 'After an ascension, buys everything that pays for itself within two minutes, many at a time.' },

		{ id: 'auto_round_up', group: 'Achievements', label: 'Round up buildings', type: 'toggle', default: false,
			help: 'Buys the last few of a building when that wins an achievement and costs next to nothing.' },
		{ id: 'auto_win_tiny', group: 'Achievements', label: 'Click the tiny cookie', type: 'action', default: false,
			help: 'Wins "Tiny cookie", which hides on the statistics page, for free.' },
		{ id: 'auto_win_slot', group: 'Achievements', label: 'Click "Here you go"', type: 'action', default: false,
			help: 'Wins it for free by clicking its own picture on the statistics page.' },
		{ id: 'auto_win_name', group: 'Achievements', label: 'Name your bakery', type: 'action', default: false,
			help: 'Wins "What\'s in a name" for free by confirming the name you already have.' },
		{ id: 'auto_win_orteil', group: 'Achievements', label: 'Be Orteil for a moment', type: 'action', default: false,
			help: 'Wins the secret "God complex" for free with his name, then puts yours back.' },
		{ id: 'auto_win_news', group: 'Achievements', label: 'Click the news 50 times', type: 'action', default: false,
			help: 'Wins "Tabloid addiction" for free in about ten seconds.' },
		{ id: 'auto_win_poke', group: 'Achievements', label: 'Poke a wrinkler', type: 'action', default: false,
			help: 'Wins "Wrinkler poker" for free with fifty careful clicks on one wrinkler, in about a minute.' },
		{ id: 'auto_win_grandma', group: 'Achievements', label: 'Sell a grandma', type: 'action', default: false,
			help: 'Wins "Just wrong" by selling one and buying her back.',
			confirm: 'Sell a grandma and buy her back? It costs up to three quarters of her price.' },
		{ id: 'auto_win_covenant', group: 'Achievements', label: 'Sign and tear a covenant', type: 'action', default: false,
			help: 'Wins "Elder calm" by signing the Elder Covenant and taking it back.',
			confirm: 'Sign the Elder Covenant and tear it up again? It costs about 67 trillion cookies and pops every wrinkler.' },
		{ id: 'auto_win_lump', group: 'Achievements', label: 'Pick a lump early', type: 'action', default: false,
			help: 'Wins "Hand-picked" if it works, while the sugar lump is mature but not ripe.',
			confirm: 'Pick the sugar lump before it is ripe? Half the time you get nothing and it starts growing again.' },
		{ id: 'auto_many', group: 'Many ascensions', label: 'Ascend over and over', type: 'choice', default: 0,
			options: [option(0, 'Off'), option(10, 'Until 10 ascensions'), option(100, 'Until 100 ascensions'), option(1000, 'Until 1,000 ascensions')],
			help: 'Pick how many and press the button; each number wins an achievement, and Off stops it.' },
		{ id: 'auto_many_go', group: 'Many ascensions', label: 'Start the ascensions', type: 'action', default: false,
			help: 'Ends every run after a single new prestige level, until you have that many ascensions.',
			confirm: 'Ascend over and over? This run ends now, each new one ends after a single prestige level, and nothing else gets done. '
				+ '1,000 times takes about ten hours if you have a million prestige levels, and weeks if you have ten thousand. '
				+ 'A restore point is stored first, and you can stop at any time.' },
		{ id: 'auto_share', group: 'Spending', label: 'Autopilot\'s share', type: 'range', default: 25, min: 1, max: 100, step: 1, unit: '%',
			help: 'The most of your bank it spends in ten minutes, apart from the garden and stocks.' }
	];

	const off = {};
	for (const item of catalogue) if (item.type !== 'action') off[item.id] = item.default;

	const presets = [
		{ id: 'auto_help', label: 'Helping hand', help: 'Safe research, the dragon and easy building achievements; every big choice stays yours.',
			values: Object.assign({}, off, { auto_research: 'calm', auto_dragon: true, auto_pet: true, auto_round_up: true }) },
		{ id: 'auto_until', label: 'Hands off until ascension', help: 'Runs the bakery with research, wrinklers, seasons, dragon and lumps, and leaves ascending to you.',
			values: Object.assign({}, off, { auto_research: 'first', auto_wrinklers: 'fattest', auto_seasons: true, auto_dragon: true, auto_pet: true,
				auto_auras: true, auto_lumps: true, auto_round_up: true }) },
		{ id: 'auto_full', label: 'Full autopilot', help: 'All but the minigames; it ascends whenever that doubles your prestige, so the game goes by in days.',
			values: Object.assign({}, off, { auto_research: 'first', auto_wrinklers: 'fattest', auto_seasons: true, auto_dragon: true, auto_pet: true,
				auto_auras: true, auto_lumps: true, auto_round_up: true, auto_ascend: 'double', auto_heavenly: true, auto_slots: true,
				auto_egg: true, auto_sugar_frenzy: true, auto_rebuild: true }),
			confirm: 'Let it play for you? It also ends your run and ascends whenever that doubles your prestige. It warns you two minutes before, and Stop keeps you here. The four minigames stay yours.' },
		{ id: 'auto_none', label: 'I decide everything', help: 'Switches the whole autopilot off.', values: Object.assign({}, off) }
	];

	const values = Object.assign({}, off);
	const on = id => !!values[id] && values[id] !== 'off';
	let clock = 0;  // the time of this tick

	// ---- The log

	const note = text => tell({ type: 'note', kind: 'autopilot', text: text });
	const bursts = {};  // what happened lately, by topic

	/** Things that come in bursts share one line, which is written once nothing was added for most of a minute. */
	function gather(topic, part) {
		const burst = bursts[topic] = bursts[topic] || { first: clock, parts: [] };
		burst.last = clock;
		burst.parts.push(part);
	}

	function sumUp(now) {
		for (const topic of Object.keys(bursts)) {
			const { first, last, parts } = bursts[topic];
			if (now && now - last < 45 * SECOND && now - first < 5 * MINUTE) continue;
			delete bursts[topic];
			note(TOPICS[topic](parts));
		}
	}

	const some = names => names.slice(0, 3).join(', ') + (names.length > 3 ? ' and ' + (names.length - 3) + ' more' : '');
	const TOPICS = {
		finds: names => names.length === 1 ? 'Bought ' + names[0] + ', a seasonal find' : 'Bought ' + names.length + ' seasonal finds: ' + some(names),
		santa: steps => 'Raised Santa to ' + steps[steps.length - 1].name + ' for ' + count(steps.reduce((sum, s) => sum + s.price, 0), 'cookie'),
		dragon: steps => {
			const aura = steps.map(s => s.aura).filter(Boolean).pop(), last = steps[steps.length - 1];
			return 'Raised the dragon ' + (steps.length > 1 ? steps.length + ' steps' : 'for ' + last.food) + (last.building ? ', and bought back what it ate' : '')
				+ (aura ? ': it knows ' + aura + ' now' : '');
		},
		rounds: goals => 'Rounded up for ' + (goals.length === 1 ? 'an achievement: ' : goals.length + ' achievements: ') + some(goals)
	};

	// ---- What the game shows

	const has = name => !!Game.Has(name);
	const found = name => has(name) || !!Game.HasUnlocked(name);
	const onSale = name => { const it = Game.Upgrades[name]; return !!it && !!it.unlocked && !it.bought && !setAside(it); };
	const setAside = it => has('Inspired checklist') && it.isVaulted();  // the player put it in the game's vault
	const buildings = () => Object.values(Game.Objects);
	const feeding = () => Game.wrinklers.filter(w => w.phase === 2);
	const playing = () => !Game.OnAscend && !(Game.AscendTimer > 0) && !(Game.ReincarnateTimer > 0);
	const challenge = () => Game.ascensionMode === 1;  // a "Born again" run
	const gain = () => Math.floor(Game.HowMuchPrestige(Game.cookiesReset + Game.cookiesEarned)) - Game.prestige;
	const say = n => typeof Beautify === 'function' ? Beautify(n) : String(Math.round(n));
	const count = (n, one, many) => say(n) + ' ' + (n === 1 ? one : many || one + 's');
	const several = b => b.bplural || b.plural;

	// ---- Money

	let spent = [];  // what went out in the last ten minutes

	/** Whether a price fits in the share, or in a part of it for things that must not crowd out the rest. */
	function afford(price, part) {
		spent = spent.filter(s => s.at > clock - 10 * MINUTE);
		const gone = spent.reduce((sum, s) => sum + s.price, 0);
		return price <= Game.cookies && gone + price <= (Game.cookies + gone) * values.auto_share / 100 * (part || 1);
	}

	const paid = price => spent.push({ at: clock, price: price });

	/** Buy an upgrade that is on sale and fits in the share. Returns whether it is bought. */
	function buyUpgrade(name) {
		const it = Game.Upgrades[name], price = onSale(name) ? it.getPrice() : Infinity;
		if (!afford(price)) return false;
		it.buy(it.pool === 'tech' ? 1 : 0);  // the player's choice of stage answers the game's "are you sure?"
		if (it.bought) paid(price);
		return !!it.bought;
	}

	/** Buy some of a building. In Sell mode the game would sell instead, so the mode is set for a moment. */
	function buyBuildings(building, amount) {
		const mode = Game.buyMode, before = building.amount;
		Game.buyMode = 1;
		try { building.buy(amount); } finally { Game.buyMode = mode; Game.storeToRefresh = 1; }
		return building.amount - before;
	}

	const DECISIONS = ['Chocolate egg', 'Bingo center/Research facility', 'A crumbly egg', 'Sacrificial rolling pins'];  // each has its own item

	/** Buy what pays off soonest, many at a time, as long as it earns its price back within so many seconds. */
	function rush(seconds) {
		const begin = performance.now(), late = () => performance.now() - begin > 4;
		const young = Date.now() - Game.startDate < 10 * MINUTE, most = Math.min(Game.cookies / 2, young ? Infinity : seconds / 4 * Game.cookiesPs);
		for (const it of Game.UpgradesInStore) {
			const plain = (it.pool === '' || it.pool === 'cookie') && !DECISIONS.includes(it.name);
			if (plain && !late() && onSale(it.name) && it.getPrice() <= most) it.buy();
		}
		const bakes = 1 + Game.cookiesPs + pace().clicks * Game.computedMouseCps;
		while (!late()) {
			const best = buildings().map(b => ({ b: b, back: b.price / (b.storedCps * Game.globalCpsMult) })).filter(o => o.back <= seconds)
				.sort((x, y) => x.b.price / bakes + x.back - y.b.price / bakes - y.back)[0];
			if (!best || !buyBuildings(best.b, 1)) return;
		}
	}

	/** What it takes to buy the last few of a building back after losing them. */
	const worth = (building, amount) => building.getReverseSumPrice(amount) / building.getSellMultiplier();

	// ---- How the run is going

	let run = '', samples = [];

	const runKey = () => [Game.fullDate, Game.startDate, Game.resets].join();  // stays the same until the new run begins

	/** After ascending or loading a save, nothing that was remembered about the old run counts any more. */
	function noticeNewRun() {
		if (runKey() === run) return;
		run = runKey();
		if (many && many.run !== run) stopMany('the game changed');
		samples = [];
		spent = [];
		visits = {};
		stay = { season: null, since: 0 };
		arrived = {};
		auraAt = poppedAt = slowSince = 0;
		trip = { phase: 'home', since: 0 };
	}

	function measure(now) {
		const last = samples[samples.length - 1];
		if (last && now >= last.at && now - last.at < 10 * SECOND) return;
		if (last && now < last.at) samples = [];
		samples.push({ at: now, baked: Game.cookiesEarned, clicks: Game.cookieClicks, golden: Game.goldenClicksLocal || 0 });
		samples = samples.filter(s => s.at > now - 30 * MINUTE);
	}

	/** Cookies, clicks and golden cookies a second over the last half hour, or over fewer minutes. */
	function pace(minutes) {
		const last = samples[samples.length - 1], first = samples.find(s => s.at >= last.at - (minutes || 30) * MINUTE);
		const seconds = first ? (last.at - first.at) / SECOND : 0;
		const each = key => seconds > 0 ? Math.max(0, last[key] - first[key]) / seconds : 0;
		return { seconds: seconds, baked: each('baked'), clicks: each('clicks'), golden: each('golden') };
	}

	/** Run the game's own sums with something changed, then put it back. Buffs are left out, and nothing can be won. */
	function whatIf(work) {
		const win = Game.Win, buffs = Game.buffs, best = Game.cookiesPsRawHighest;
		Game.Win = () => {};
		Game.buffs = {};
		try {
			return work();
		} finally {
			Game.Win = win;
			Game.buffs = buffs;
			Game.cookiesPsRawHighest = best;
			Game.CalculateGains();
		}
	}

	/** Cookies a second with clicks, wrinklers and the dragon's own golden cookie effects. For use inside whatIf(). */
	function income() {
		const now = pace(), aura = name => Game.auraMult(name), eaten = Game.cpsSucked || 0;
		const fed = 1.1 * (1 + aura('Dragon Guts') * 0.2) * feeding().length;
		const clicks = now.clicks * Game.computedMouseCps;
		// About 7% of golden cookies give the effect of a dragon aura that is on, from the odds in the game's code.
		const lucky = now.golden * 0.07 * (has('Get lucky') ? 2 : 1);
		const baked = Game.cookiesPs * (1 - eaten + eaten * fed) + clicks
			+ lucky * aura('Dragonflight') * 10 * 1110 * clicks
			+ lucky * aura('Reaper of Fields') * 60 * 14 * (Game.cookiesPs + clicks);
		return hunting() ? baked * (1 + aura('Mind Over Matter') / 2) : baked;  // it more than halves the time a season takes
	}

	const hunting = () => on('auto_seasons') && has('Season switcher') && Game.season !== 'valentines' && !!HIDES[Game.season] && unfound(Game.season).length > 0;

	// ---- Grandmas and wrinklers

	const STAGES = ['One mind', 'Communal brainsweep', 'Elder Pact'];  // each of these wakes the elders a little more

	function research() {
		const allowed = ['calm', 'first', 'second', 'third'].indexOf(values.auto_research);
		const lab = ['Bingo center/Research facility'].concat(Object.values(Game.Upgrades).filter(u => u.pool === 'tech').map(u => u.name));
		const name = lab.find(name => !STAGES.slice(allowed).includes(name) && buyUpgrade(name));
		if (!name) return;
		const stage = STAGES.indexOf(name);
		if (stage < 0) return note('Bought research: ' + name + ', small change by now');
		note('Bought ' + name + ': stage ' + (stage + 1) + ' of the Grandmapocalypse, as you chose'
			+ (stage === 0 ? '. The pledge that calms the elders comes with the last research' : ''));
	}

	function elders() {
		if (has('Elder Covenant')) return;
		if (values.auto_elders === 'covenant' && buyUpgrade('Elder Covenant')) {
			return note('Signed the Elder Covenant: the elders stay calm for good, for 5% of your cookies');
		}
		if (buyUpgrade('Sacrificial rolling pins')) note('Bought Sacrificial rolling pins: pledges last twice as long');
		else if (buyUpgrade('Elder Pledge')) note('Pledged to the elders: calm for ' + Math.round(Game.pledgeT / Game.fps / 60) + ' minutes');
	}

	let arrived = {}, poppedAt = 0, told = false;  // when each wrinkler began to feed, and when the last one was popped

	function wrinklers(now) {
		for (const w of Game.wrinklers) arrived[w.id] = w.phase === 2 ? arrived[w.id] || now : 0;
		if (job && job.id === 'auto_win_poke') return;
		const rule = values.auto_wrinklers, hours = Number(rule);
		const fed = feeding().filter(w => w.type !== 1 || values.auto_pop_shiny).sort((a, b) => arrived[a.id] - arrived[b.id]);
		const wanted = season => Game.season === season && unfound(season).length > 0;
		if (!wanted('halloween')) told = false;
		if (!fed.length) return;
		if (wanted('halloween')) {
			if (!told) note('Popping wrinklers as they come: each may drop a Halloween cookie');
			told = true;
			pop(fed.filter(w => now - arrived[w.id] >= 5 * SECOND), now);
		} else if (wanted('easter') && Game.seasonT > 0 && Game.seasonT < Game.fps * 60) {
			note('Popped ' + count(fed.length, 'wrinkler') + ' before Easter ends: each may drop an egg');
			pop(fed, now);
		} else if (hours && now - arrived[fed[0].id] >= hours * HOUR) {
			note('Popped ' + count(fed.length, 'wrinkler') + ' after ' + hours + ' hours of feeding');
			pop(fed, now);
		} else if (rule === 'fattest' && now - Math.max(poppedAt, arrived[fed[0].id]) >= HOUR && ringFull()) {
			note('Popped the fattest wrinkler: the ring is full, and a new one can take its place');
			pop(fed.slice(0, 1), now);
		}
	}

	const ringFull = () => Game.wrinklers.filter(w => w.phase > 0).length >= Game.getWrinklersMax();

	/** The way the game itself pops them for the Elder Pledge. */
	function pop(list, now) {
		if (list.length) poppedAt = now;
		list.forEach(w => { w.hp = arrived[w.id] = 0; });
	}

	// ---- Seasons

	const ORDER = ['christmas', 'valentines', 'halloween', 'easter'];
	const NAMES = { christmas: 'Christmas', valentines: "Valentine's day", halloween: 'Halloween', easter: 'Easter', fools: 'Business day' };
	const HIDES = { christmas: 'reindeerDrops', valentines: 'heartDrops', halloween: 'halloweenDrops', easter: 'easterEggs' };
	let visits = {}, stay = { season: null, since: 0 };

	const unfound = season => (Game[HIDES[season]] || []).filter(name => !found(name));

	/** Hearts come one by one. Each needs the last one bought and enough cookies baked. */
	function hearts() {
		const next = [];
		for (const name of Game.heartDrops || []) {
			const it = Game.Upgrades[name], from = it && it.unlockAt ? it.unlockAt.cookies : 0;
			if (has(name)) continue;
			if (!it || !(it.unlocked || Game.cookiesEarned >= from) || !afford(it.getPrice())) break;
			next.push(name);
		}
		return visits.valentines && Game.season !== 'valentines' && next.length < 2 ? [] : next;  // not back for a single one
	}

	/** What there is to find in a season right now. */
	function missing(season) {
		if (season === 'valentines') return hearts();
		if (season === 'halloween' && !(Game.elderWrath > 0) && !feeding().length) return [];
		return (season === 'christmas' && !found('A festive hat') ? ['A festive hat'] : []).concat(unfound(season));
	}

	function seasons(now) {
		if (buyFind() || raiseSanta() || !has('Season switcher') || challenge()) return;
		const here = Game.season;
		if (stay.season !== here) {
			stay = { season: here, since: now };
			visits[here] = (visits[here] || 0) + 1;
		}
		const open = ORDER.filter(season => missing(season).length);
		if (open.includes(here) && (now - stay.since < DAY || open.length === 1)) return;
		const next = open.filter(season => season !== here).sort((a, b) => (visits[a] || 0) - (visits[b] || 0))[0];
		const target = next || values.auto_season_home;
		if (target === here || target === 'none') return;
		const why = next ? ' to look for ' + count(missing(next).length, 'thing') : ' to stay, because everything else is found';
		if (switchTo(target)) note('Switched to ' + NAMES[target] + why);
	}

	/** Buy a season's biscuit. The calendar's own season comes back for free by cancelling the current one. */
	function switchTo(season) {
		const current = Game.season && Game.Upgrades[Game.seasons[Game.season].trigger];
		if (season !== Game.baseSeason) buyUpgrade(Game.seasons[season].trigger);
		else if (current && current.bought) current.buy();
		return Game.season === season;
	}

	/** Buy something a season gave. The Chocolate egg is worth most at the very end, so it stays. */
	function buyFind() {
		const names = (Game.seasonDrops || []).concat('A festive hat', "Santa's dominion", 'Wrinkler ambergris');
		const name = names.find(name => name !== 'Chocolate egg' && buyUpgrade(name));
		if (name === 'Wrinkler ambergris') note('Bought ' + name + ', which a wrinkler dropped');
		else if (name) gather('finds', name);
		return !!name;
	}

	function raiseSanta() {
		const level = Game.santaLevel, price = Math.pow(level + 1, level + 1);
		if (!has('A festive hat') || level >= 14 || !afford(price + 1)) return false;
		inPanel('santa', () => Game.UpgradeSanta());
		if (Game.santaLevel === level) return false;
		paid(price);
		gather('santa', { name: Game.santaLevels[Game.santaLevel], price: price });
		return true;
	}

	/** Santa and the dragon only work through their panel. This leaves the panels as they were. */
	function inPanel(tab, work) {
		const open = Game.specialTab;
		Game.specialTab = tab;
		try {
			work();
		} finally {
			Game.specialTab = open || tab;
			Game.ToggleSpecialMenu(open ? 1 : 0);
		}
	}

	// ---- The dragon

	const GIFTS = ['Dragon scale', 'Dragon claw', 'Dragon fang', 'Dragon teddy bear'];
	const EARTH_SHATTERER = 5;
	let petting = { quarter: 0, left: 0 }, auraAt = 0;

	/** The buildings that the next step takes. The first five steps take cookies instead. */
	function dragonFood() {
		const level = Game.dragonLevel, last = Game.dragonLevels.length - 1;
		if (level < 5) return [];
		if (level < last - 2) return [[Game.ObjectsById[level - 5], 100]];
		return buildings().map(b => [b, level === last - 2 ? 50 : 200]);
	}

	function raiseDragon() {
		if (buyUpgrade('A crumbly egg')) return note('Bought a crumbly egg: there is a dragon in it');
		while (has('A crumbly egg') && feedDragon() && Game.dragonLevel < 5);
	}

	/** One step. The buildings it takes are bought back at once, and that is what counts as the price. */
	function feedDragon() {
		const level = Game.dragonLevel, step = Game.dragonLevels[level];
		if (!step || !step.cost || !step.cost()) return false;
		const food = dragonFood(), price = level < 5 ? 1e6 * Math.pow(2, level) : food.reduce((sum, [b, n]) => sum + worth(b, n), 0);
		if (!afford(price)) return false;
		inPanel('dragon', () => Game.UpgradeDragon());
		if (Game.dragonLevel === level) return false;
		paid(price);
		food.forEach(([b, n]) => buyBuildings(b, n));
		const aura = level >= 4 && food.length < 2 ? Game.dragonAuras[level - 3] : null;
		gather('dragon', { aura: aura && aura.name, building: food.length > 0,
			food: !food.length ? count(price, 'cookie') : food[0][1] + ' ' + (food.length > 1 ? 'of each building' : several(food[0][0])) });
		return true;
	}

	/** Which gift can drop changes every quarter of an hour, so each quarter gets a turn. */
	function pet(now) {
		const wanted = GIFTS.filter(name => Game.Upgrades[name] && !found(name)), quarter = Math.floor(now / (15 * MINUTE));
		if (!has('Pet the dragon') || Game.dragonLevel < 8 || !wanted.length) return;
		if (petting.quarter !== quarter) petting = { quarter: quarter, left: 60 };
		if (petting.left-- <= 0) return;
		inPanel('dragon', () => { Game.ToggleSpecialMenu(1); Game.ClickSpecialPic(); });
		const got = wanted.find(found);
		if (!got) return;
		petting.left = 0;
		note('Petted the dragon and got its ' + got);
	}

	function auras(now) {
		if (Game.dragonLevel < 5 || Game.promptOn || now - auraAt < 30 * MINUTE) return;
		const best = bestAuras(), dearest = buildings().filter(b => b.amount > 0).pop(), price = dearest ? worth(dearest, 1) : 0;
		if (best.gain < 1.03 || !afford(price)) return;
		const slot = best.set.includes(Game.dragonAura) ? 1 : 0;
		const aura = best.set.find(id => id !== Game.dragonAura && id !== Game.dragonAura2);
		if (aura === undefined || !setAura(aura, slot)) return;
		auraAt = now;
		if (dearest && buyBuildings(dearest, 1)) paid(price);
		note('Switched the dragon to ' + Game.dragonAuras[aura].name + ': about ' + Math.round((best.gain - 1) * 100) + '% more cookies');
	}

	/** Try every aura the dragon knows in the game's own sums, then every partner for the best one. */
	function bestAuras() {
		const now = [Game.dragonAura, Game.dragonAura2], two = Game.dragonLevel >= Game.dragonLevels.length - 1;
		const known = Object.keys(Game.dragonAuras).map(Number).filter(id => id > 0 && Game.dragonLevel >= id + 4);
		const bakes = (first, second) => {
			Game.dragonAura = first;
			Game.dragonAura2 = second;
			Game.CalculateGains();
			return income();
		};
		const top = (list, score) => list.map(id => [score(id), id]).sort((a, b) => b[0] - a[0])[0][1];
		return whatIf(() => {
			try {
				const today = bakes(now[0], now[1]), first = top(known, id => bakes(id, 0));
				const others = two ? known.filter(id => id !== first) : [], second = others.length ? top(others, id => bakes(first, id)) : 0;
				return { set: second ? [first, second] : [first], gain: today > 0 ? bakes(first, second) / today : 1 };
			} finally {
				[Game.dragonAura, Game.dragonAura2] = now;
			}
		});
	}

	function setAura(id, slot) {
		inPanel('dragon', () => { Game.SetDragonAura(id, slot); Game.ConfirmPrompt(); });
		if (Game.promptOn) Game.ClosePrompt();
		Game.recalculateGains = 1;
		return (slot ? Game.dragonAura2 : Game.dragonAura) === id;
	}

	// ---- Sugar lumps

	const lumpsToKeep = () => Math.max(values.auto_lump_keep, has('Sugar baking') ? 100 : 0);

	/** The usual order: the four minigames, a full garden, strong cursors, then level 10 for the rest. */
	function nextLevel() {
		const plan = [['Wizard tower', 1], ['Temple', 1], ['Farm', 1], ['Bank', 1], ['Farm', 9], ['Cursor', has('Luminous gloves') ? 20 : 12]];
		const step = plan.find(([name, level]) => Game.Objects[name] && Game.Objects[name].level < level);
		if (step) return Game.Objects[step[0]].amount > 0 ? Game.Objects[step[0]] : null;  // a level needs the building first
		return buildings().find(b => b.amount > 0 && b.level < 10) || null;
	}

	function lumps() {
		const it = !challenge() && Game.canLumps() && !Game.promptOn ? nextLevel() : null, level = it ? it.level : 0;
		if (!it || Game.lumps - (level + 1) < lumpsToKeep()) return;
		it.levelUp();
		if (Game.promptOn) Game.ConfirmPrompt();  // some players have the game ask before it spends lumps
		if (it.level > level) note('Raised ' + several(it) + ' to level ' + it.level + ' for ' + count(it.level, 'sugar lump'));
	}

	// ---- Ascending

	const FIRST = ['Legacy', 'Heavenly cookies', 'Heralds', 'Permanent upgrade slot I', 'Heavenly luck', 'Tin of british tea biscuits',
		'Box of macarons', 'Box of brand biscuits', 'How to bake your dragon',  // 365 chips
		'Season switcher', 'Tin of butter cookies', 'Starter kit',
		'Twin Gates of Transcendence', 'Angels', 'Archangels', 'Virtues', 'Dominions', 'Kitten angels', 'Persistent memory',
		'Halo gloves', 'Lasting fortune', 'Lucky digit', 'Starter kitchen', 'Permanent upgrade slot II', 'Decisive fate', 'Unholy bait',
		'Belphegor', 'Mammon', 'Abaddon', 'Satan', 'Synergies Vol. I', 'Divine discount', 'Divine sales', 'Divine bakeries',
		'Cherubim', 'Asmodeus', 'Seraphim', 'Beelzebub', 'Synergies Vol. II', 'Lucky number'];  // from here on the cheapest first
	const LUCKY = [['Lucky digit', 1], ['Lucky number', 2], ['Lucky payout', 4]];  // and how many sevens the level needs to show them
	const PRETTY = ['Classic dairy selection', 'Fanciful dairy selection', 'Basic wallpaper assortment', 'Distinguished wallpaper assortment',
		'Golden cookie alert sound', 'Sound test', 'Wrapping paper'];  // only for looks, so only when they are next to nothing
	const SLOTS = ['I', 'II', 'III', 'IV', 'V'].map(n => 'Permanent upgrade slot ' + n);

	// One ascension: home -> packing -> popping -> rising -> shopping -> home
	let trip = { phase: 'home', since: 0 };
	let savedAt = 0, askedSince = 0;
	let many = null;  // ascending over and over: { run, last, seen, took, held }

	/** Why this is a good moment to ascend, or ''. */
	function timeToGo() {
		const levels = gain(), rule = values.auto_ascend;
		if (levels < values.auto_ascend_gain) return '';
		if (rule === 'gain') return 'the gain you asked for';
		if (rule === 'double' && levels >= Game.prestige) return Game.prestige ? 'your prestige doubles' : 'a good first time';
		return rule === 'pace' && slowing() ? 'the run is slowing down' : '';
	}

	let slowSince = 0;

	/** Whether the bonus from prestige has grown slower than the run's average for ten minutes. 100 stands for the CpS without any. */
	function slowing() {
		const now = pace(10), seconds = (clock - Game.startDate) / SECOND, total = Game.cookiesReset + Game.cookiesEarned;
		const baked = now.baked + Game.cookiesPs * Game.cpsSucked * feeding().length * 1.1;  // wrinklers give it back later
		const after = Game.HowMuchPrestige(total), grows = baked / (3 * total) * after / (100 + after);
		const slow = now.seconds > 9 * 60 && grows <= Math.log((100 + after) / (100 + Game.prestige)) / (seconds + 300);
		slowSince = slow ? slowSince || clock : 0;
		return slow && clock - slowSince >= 10 * MINUTE;
	}

	function ascension(now) {
		if (Game.OnAscend) return heaven(now);
		if (Game.AscendTimer > 0) return;
		if (trip.phase === 'rising' || trip.phase === 'shopping') trip = { phase: 'home', since: now };  // someone else came back down
		if (many && again(now)) return;
		if (trip.phase === 'home') return on('auto_ascend') && !challenge() && decide(now);
		if (!on('auto_ascend')) {
			trip = { phase: 'home', since: now };
			return note('Stayed here: ascending was switched off');
		}
		if (trip.phase === 'popping' && (feeding().length ? 10 : 1) * SECOND <= now - trip.since) return leave(now);
		if (trip.phase !== 'packing' || now - trip.since < 2 * MINUTE || waiting(now)) return;
		Game.CollectWrinklers();
		trip = { phase: 'popping', since: now };
	}

	function decide(now) {
		if (now < (trip.notBefore || 0)) return;
		const why = timeToGo();
		if (!why) return on('auto_sugar_frenzy') && sugarFrenzy(cookiesToGo());
		if (values.auto_ascend === 'pace' && on('auto_sugar_frenzy')) sugarFrenzy(null);
		trip = { phase: 'packing', since: now };
		tell({ type: 'note', kind: 'alert', text: 'Ascending in 2 minutes: ' + why + '. Press Stop to stay' });
	}

	/** Whether the game is asking the player something. After ten minutes nobody is there, and the question goes away. */
	function asked(now) {
		askedSince = Game.promptOn ? askedSince || now : 0;
		if (askedSince && now - askedSince > 10 * MINUTE) Game.ClosePrompt();
		return !!Game.promptOn;
	}

	/** Good reasons to hold on a little longer. */
	function waiting(now) {
		const age = now - trip.since, boost = Object.values(Game.buffs).some(b => b.time > 0 && (b.multCpS > 1 || b.multClick > 1));
		if (asked(now)) return true;
		if (boost && age < (Game.hasBuff('Sugar frenzy') ? 70 : 7) * MINUTE) return true;
		if (on('auto_heavenly') && age < 12 * MINUTE && sevensAhead()) return true;
		return Game.T % (Game.fps * 60) > Game.fps * 50;  // the game's own save must not fall in the middle of this
	}

	/** The Lucky upgrades are only on offer while the prestige level contains enough sevens. That can be worth ten more minutes. */
	function sevensAhead() {
		const [name, sevens] = LUCKY.find(([name]) => !has(name)) || [];
		const level = Game.prestige + gain(), enough = n => String(n).split('7').length > sevens;
		if (!name || Game.heavenlyChips + gain() < 3 * Game.Upgrades[name].getPrice() || enough(level)) return false;
		const soon = level / 3 * pace(10).baked * 600 / (Game.cookiesReset + Game.cookiesEarned);
		for (let more = 1; more <= Math.min(soon, 1000); more++) if (enough(level + more)) return true;  // huge levels swallow a + 1
		return false;
	}

	/** Cookies still to bake until the rule is met, or null if that can't be told. */
	function cookiesToGo() {
		if (values.auto_ascend === 'pace') return null;
		const levels = Math.max(values.auto_ascend_gain, values.auto_ascend === 'double' ? Game.prestige : 0);
		return Game.HowManyCookiesReset(Game.prestige + levels) - Game.cookiesReset - Game.cookiesEarned;
	}

	/** It lasts an hour and works once per run, so it is kept for the last hour, when it makes most. */
	function sugarFrenzy(toGo) {
		const normal = pace().baked * 3600, last = toGo === null ? !!timeToGo() : normal > 0 && toGo < 3 * normal && toGo > normal / 2;
		if (!last || !onSale('Sugar frenzy') || Game.lumps - 1 < lumpsToKeep() || Game.promptOn) return;
		Game.Upgrades['Sugar frenzy'].buy();
		if (Game.promptOn) Game.ConfirmPrompt();
		if (Game.hasBuff('Sugar frenzy')) note('Used the Sugar frenzy: this is about the last hour before ascending');
	}

	/** Store a restore point, then go. All in one go, so that nothing else can come in between. */
	function leave(now) {
		if (!vault || !vault.keep('Before ascending')) {
			trip = { phase: 'home', since: now, notBefore: now + 10 * MINUTE };
			return note("Did not ascend, because a restore point couldn't be stored");
		}
		sumUp();
		const best = on('auto_slots') ? favourites() : null;
		if (on('auto_egg')) attempt(crackEgg);
		const levels = gain();
		goUp();
		trip = { phase: 'rising', since: now, best: best };
		note('Ascended for ' + count(levels, 'new prestige level') + '. The restore point is called "Before ascending"');
	}

	/** The game's own "Buy all" would open the egg too early. It leaves out what is in the game's vault. */
	function keepEgg() {
		if (!has('Inspired checklist') || !onSale('Chocolate egg')) return;
		Game.Upgrades['Chocolate egg'].vault();
		Game.upgradesToRebuild = 1;
		note("Put the Chocolate egg in the game's vault until the end of the run");
	}

	/** Everything is about to be lost, so sell it: the egg pays a twentieth of what is in the bank. */
	function crackEgg() {
		const egg = Game.Upgrades['Chocolate egg'];
		if (!egg || !egg.unlocked || egg.bought || egg.getPrice() > Game.cookies) return;
		if (on('auto_auras') && Game.dragonLevel >= EARTH_SHATTERER + 4 && !Game.hasAura('Earth Shatterer')) setAura(EARTH_SHATTERER, 0);
		buildings().forEach(b => { if (b.amount > 0) b.sell(-1); });
		const before = Game.cookiesEarned;
		egg.buy();
		note('Sold everything and opened the Chocolate egg for ' + say(Game.cookiesEarned - before) + ' cookies');
	}

	/** On the heavenly screen. Whoever went up decides when to come back down. */
	function heaven(now) {
		if (trip.phase !== 'shopping') {
			const mine = trip.phase === 'rising';  // otherwise the player went up
			trip = { phase: 'shopping', since: now, mine: mine, quick: mine && trip.quick, best: trip.best || null, bought: [], failed: [] };
		}
		if (now - trip.since < (trip.quick ? 0 : 300) || Game.promptOn) return;
		trip.since = now;
		if (on('auto_heavenly') && buyHeavenly()) return;
		if (trip.quick) return startOver(now);
		if (on('auto_slots') && fillSlot()) return;
		if (!trip.summed && trip.bought.length) note(shoppingList(trip.bought));
		else if (!trip.summed && trip.mine && !on('auto_heavenly')) note('You have ' + count(Game.heavenlyChips, 'heavenly chip') + ' to spend. Reincarnate when you are ready');
		else if (trip.mine && on('auto_heavenly')) startOver(now);
		trip.summed = true;
	}

	const shoppingList = names => 'Bought ' + count(names.length, 'heavenly upgrade') + ': ' + some(names);

	function buyHeavenly() {
		const chips = Game.heavenlyChips, open = Game.PrestigeUpgrades.filter(u => u.pool === 'prestige' && u.canBePurchased && !u.bought
			&& u.getPrice() <= chips && u.name !== 'Shimmering veil' && !trip.failed.includes(u.id)
			&& (!PRETTY.includes(u.name) || u.getPrice() <= chips / 100));
		const rare = open.find(u => LUCKY.some(([name]) => name === u.name) && u.getPrice() <= chips / 3);  // next time it may not show up
		const next = rare || FIRST.map(name => Game.Upgrades[name]).find(u => open.includes(u)) || open.sort((a, b) => a.getPrice() - b.getPrice())[0];
		if (!next) return false;
		Game.PurchaseHeavenlyUpgrade(next.id);
		if (Game.promptOn) Game.ClosePrompt();  // a new slot asks what to put in it, which comes later
		(next.bought ? trip.bought : trip.failed).push(next.bought ? next.name.replace(/&\w+;/g, '') : next.id);
		return true;
	}

	/** The upgrades to keep for good: those that add most, and more so the longer they take to get again. */
	function favourites() {
		const seasonal = (Game.seasonDrops || []).concat('A festive hat', 'A crumbly egg');
		const list = Object.values(Game.Upgrades).filter(u => u.bought && u.unlocked && !u.noPerm && (u.pool === '' || u.pool === 'cookie') && !seasonal.includes(u.name));
		const price = new Map(list.map(u => [u, Math.max(10, u.getPrice())]));
		const dear = list.sort((a, b) => price.get(b) - price.get(a)).filter((u, i) => u.kitten || i < 60);
		return whatIf(() => {
			const without = u => {
				const bought = u.bought;
				u.bought = 0;
				try { Game.CalculateGains(); return income(); } finally { u.bought = bought; }
			};
			Game.CalculateGains();
			const all = income(), score = new Map(dear.map(u => [u, (all > 0 ? Math.log(all / without(u)) : 1) * Math.log10(price.get(u))]));
			return dear.sort((a, b) => score.get(b) - score.get(a)).map(u => u.id);
		});
	}

	/** Put one more upgrade into a slot, the way a player does. Returns whether that changed something. */
	function fillSlot() {
		if (!trip.best) trip.best = favourites();
		const slots = SLOTS.map((name, slot) => has(name) ? slot : -1).filter(slot => slot >= 0), best = trip.best.slice(0, slots.length);
		const slot = slots.find(slot => !best.includes(Game.permanentUpgrades[slot])), id = best.find(id => !Game.permanentUpgrades.includes(id));
		if (slot === undefined || id === undefined) return false;
		Game.AssignPermanentSlot(slot);
		Game.PutUpgradeInPermanentSlot(id, slot);
		Game.ConfirmPrompt();
		if (Game.promptOn) Game.ClosePrompt();
		if (Game.permanentUpgrades[slot] !== id) {
			trip.best = trip.best.filter(other => other !== id);
			return true;
		}
		note('Kept ' + Game.UpgradesById[id].name + ' for good, in slot ' + (slot + 1));
		return true;
	}

	let veilDown = false;  // whether the player's Shimmering veil was off when the last run ended, until it is off again

	function goUp() {
		veilDown = veilDown || has('Shimmering veil') && has('Shimmering veil [on]') && !has('Shimmering veil [off]');
		Game.Ascend(1);
	}

	/** The game puts the veil up in every new run, and nobody would click while it is. The switch that takes it down is free. */
	function lowerVeil() {
		if (!veilDown || !onSale('Shimmering veil [on]')) return;
		veilDown = false;
		if (has('Shimmering veil [off]')) Game.Upgrades['Shimmering veil [on]'].buy();
	}

	function startOver(now) {
		Game.Reincarnate(1);
		if (Game.OnAscend) return;
		trip = { phase: 'home', since: now };
		if (now - savedAt > MINUTE || !many) Game.toSave = true;  // like pressing Save, because the game's own save is a minute away
		if (Game.toSave) savedAt = now;
		if (many && !many.held) return counted(now);
		note('Started a new run with ' + count(Game.prestige, 'prestige level'));
	}

	// ---- Ascending over and over, for the achievements that count ascensions

	/** End this run as soon as it is worth one level, which makes the game count an ascension. Returns whether it is at it. */
	function again(now) {
		const away = now - many.seen > 10 * MINUTE, goal = values.auto_many;
		many.seen = now;
		if (away || (many.held && now - many.held > 10 * MINUTE)) stopMany(away && !many.held ? 'of a long break' : '');
		else if (!goal && !many.held) hold(now);
		else if (goal && many.held) goOn(now);
		if (!many || many.held) return false;
		if (Game.resets >= goal) {
			many = null;
			note('Done: you have ascended ' + count(Game.resets, 'time'));
		} else if (!asked(now)) shortRun(now);
		return true;
	}

	function shortRun(now) {
		if (gain() < 1) return rush(Infinity);
		if (feeding().length) return Game.CollectWrinklers();  // they pay in the next frame
		goUp();
		Game.AscendTimer = Game.AscendDuration;  // like pressing Esc, which skips the animation
		trip = { phase: 'rising', since: now, quick: true };
	}

	/** Switched off, or the bot is paused. Which of the two can't be told, so it goes on if this is over within ten minutes. */
	function hold(now) {
		many.held = now;
		note('Stopped ascending over and over. You have ' + count(Game.resets, 'ascension'));
	}

	function goOn(now) {
		many.held = 0;
		many.last = now;
		note('Going on: ' + progress());
	}

	const toDo = () => values.auto_many - Game.resets;

	function startMany() {
		if (!vault.keep('Before ascending over and over')) return note("Did not start, because a restore point couldn't be stored");
		many = { run: runKey(), last: clock, seen: clock, took: [], held: 0 };
		note('Ascending over and over: ' + say(toDo()) + ' to go. The count stands next to the button');
	}

	function counted(now) {
		many.run = runKey();
		if (now - many.seen > 10 * MINUTE) return stopMany('of a long break');  // it was stopped in the middle of an ascension
		many.took = many.took.concat(now - many.last).slice(-10);
		many.last = many.seen = now;
		if (toDo() > 0 && (toDo() < 10 || Game.resets % 10 === 0)) note(progress());
	}

	/** End it for good. When it was held before, the player knows already. */
	function stopMany(why) {
		if (!many.held) note('Stopped ascending over and over, because ' + why + '. You have ' + count(Game.resets, 'ascension'));
		many = null;
	}

	/** Such as: 37 of 1,000 ascensions, about 6 hours to go */
	function progress() {
		const each = many.took.length ? many.took.reduce((sum, ms) => sum + ms, 0) / many.took.length : 0;
		return say(Game.resets) + ' of ' + say(values.auto_many) + ' ascensions' + (each ? ', about ' + spell(each * toDo()) + ' to go' : '');
	}

	function spell(ms) {
		if (ms < 90 * MINUTE) return count(Math.max(1, Math.round(ms / MINUTE)), 'minute');
		return ms < 2 * DAY ? count(Math.round(ms / HOUR), 'hour') : count(Math.round(ms / DAY), 'day');
	}

	// ---- Achievements that take a little care

	let job = null;  // the one being worked on: { id, wins, every, next, left, step }

	function roundUp() {
		const goals = [];
		for (const b of buildings().filter(b => b.amount > 0)) {
			const wins = Object.values(b.tieredAchievs || {}).filter(a => !a.won && Game.Tiers[a.tier] && Game.Tiers[a.tier].achievUnlock > b.amount);
			const goal = Math.min(...wins.map(a => Game.Tiers[a.tier].achievUnlock));
			if (goal < Infinity) goals.push({ building: b, goal: goal, price: b.getSumPrice(goal - b.amount) });
		}
		const best = goals.sort((a, b) => a.price - b.price)[0];
		if (!best || !afford(best.price, 0.2)) return;
		buyBuildings(best.building, best.goal - best.building.amount);
		paid(best.price);
		gather('rounds', best.goal + ' ' + several(best.building));
	}

	/** Answer the game's own question about the bakery's name. */
	function rename(name) {
		Game.bakeryNamePrompt();
		l('bakeryNameInput').value = name;
		Game.ConfirmPrompt();
		if (Game.promptOn) Game.ClosePrompt();
	}

	function sellGrandma() {
		Game.Objects.Grandma.sell(1);
		buyBuildings(Game.Objects.Grandma, 1);
	}

	/** One click on a wrinkler, once it has recovered from the last. Three quick ones would pop it. */
	function poke(work) {
		const it = work.wrinkler && work.wrinkler.phase === 2 ? work.wrinkler : feeding()[0];
		if (!it || Game.T % 5 === 0 || Game.T < (work.from || 0) || Game.specialTabHovered) return false;
		Object.assign(work, { wrinkler: it, from: Game.T + 25 });
		it.selected = 1;
		Game.Click = 1;
		Game.lastClickedEl = l('backgroundLeftCanvas');
		return true;
	}

	const start = (id, every, times, step) => {
		job = { id: id, wins: ACTIONS[id].wins, every: every, next: 0, left: times, step: step };
		note('Working on "' + job.wins + '", which takes a moment');
	};

	const ACTIONS = {
		auto_win_tiny: { wins: 'Tiny cookie', go: () => Game.ClickTinyCookie() },
		auto_win_slot: { wins: 'Here you go', go: () => Game.Achievements['Here you go'].click() },
		auto_win_name: { wins: "What's in a name", go: () => rename(Game.bakeryName) },
		auto_win_orteil: { wins: 'God complex', go: () => { const mine = Game.bakeryName; rename('Orteil'); rename(mine); } },
		auto_win_news: { wins: 'Tabloid addiction', not: () => Game.windowW < Game.tickerTooNarrow && 'Make the game window wider first',
			go: () => start('auto_win_news', 200, 60, () => !!Game.tickerL.dispatchEvent(new Event('click'))) },
		auto_win_poke: { wins: 'Wrinkler poker', not: () => !feeding().length && 'There is no wrinkler to poke',
			go: () => start('auto_win_poke', 100, 70, poke) },
		auto_win_grandma: { wins: 'Just wrong', go: sellGrandma, not: () => Game.Objects.Grandma.amount < 2 ? 'You need two grandmas for this'
			: Game.cookies < Game.Objects.Grandma.getPrice() && "You can't pay to get her back yet" },
		auto_win_covenant: { wins: 'Elder calm', go: () => { Game.Upgrades['Elder Covenant'].buy(); Game.Upgrades['Revoke Elder Covenant'].buy(); },
			not: () => !onSale('Elder Covenant') ? 'The elders offer it after your first pledge' : Game.cookies < 6.7e13 && 'It costs about 67 trillion cookies' },
		auto_win_lump: { wins: 'Hand-picked', go: () => Game.clickLump(), not: () => {
			const age = Date.now() - Game.lumpT;
			return (!Game.canLumps() || challenge() || age < Game.lumpMatureAge || age >= Game.lumpRipeAge) && 'Only while the lump is mature but not ripe';
		} },
		auto_many_go: { go: startMany, not: () => many && !many.held ? progress() : !values.auto_many ? 'Pick a number of ascensions first'
			: !vault ? 'There is no place for restore points' : challenge() ? 'Not in a "Born again" run'
			: Game.resets >= values.auto_many && 'You have ascended ' + count(Game.resets, 'time') + ' already' }
	};

	/** Why an action can't be done right now, or ''. */
	function obstacle(id) {
		const it = ACTIONS[id], reason = it.not && it.not();
		if (id === 'auto_many_go' && reason) return reason;
		if (it.wins && !Game.Achievements[it.wins]) return 'Not in this version of the game';
		if (it.wins && Game.HasAchiev(it.wins)) return 'You already have this one';
		if (job) return 'Still working on ' + job.wins;
		if ((many && !many.held) || !playing()) return 'Not while ascending';
		return reason || (Game.promptOn ? 'Close the open question first' : '');
	}

	function act(id) {
		const it = ACTIONS[id];
		if (!it || !Game.ready) return false;
		clock = Date.now();
		return !!attempt(() => {
			noticeNewRun();
			if (obstacle(id)) return false;
			it.go();
			if (!it.wins || job) return true;
			const won = !!Game.HasAchiev(it.wins);
			if (won) note('Won "' + it.wins + '"');
			else if (id === 'auto_win_lump') note('Picked the lump early and got nothing this time');
			return won || id === 'auto_win_lump';
		});
	}

	function work(now) {
		if (!job || now < job.next) return;
		job.next = now + job.every;
		if (Game.HasAchiev(job.wins)) note('Won "' + job.wins + '"');
		else if (job.left <= 0) note('Gave up on "' + job.wins + '" for now');
		else {
			if (job.step(job)) job.left--;
			return;
		}
		job = null;
	}

	// ---- The part itself

	const TASKS = [
		{ id: 'auto_elders', every: 2 * SECOND, go: elders },
		{ id: 'auto_wrinklers', also: 'auto_seasons', every: 2 * SECOND, go: wrinklers },
		{ id: 'auto_seasons', every: SECOND, go: seasons },
		{ id: 'auto_research', every: 5 * SECOND, go: research },
		{ id: 'auto_dragon', every: 5 * SECOND, go: raiseDragon },
		{ id: 'auto_pet', every: 250, go: pet },
		{ id: 'auto_auras', every: MINUTE, go: auras },
		{ id: 'auto_lumps', every: 5 * SECOND, go: lumps },
		{ id: 'auto_round_up', every: 5 * SECOND, go: roundUp },
		{ id: 'auto_egg', every: 5 * SECOND, go: keepEgg },
		{ id: 'auto_rebuild', every: 100, go: () => Game.resets > 0 && rush(120) }
	];
	const FAULTS = {};  // when something that failed may be tried again

	/** Run something that must never stop the rest. Tells the player once if it keeps failing. */
	function attempt(go, id) {
		try {
			return go(clock);
		} catch (problem) {
			if (id && !FAULTS[id]) note('Something went wrong with "' + label(id) + '", so it rests for a while: ' + (problem && problem.message));
			if (id) FAULTS[id] = clock + 10 * MINUTE;
			return undefined;
		}
	}

	const label = id => (catalogue.find(item => item.id === id) || { label: id }).label;

	function apply(wanted) {
		for (const id of Object.keys(off)) values[id] = wanted && id in wanted ? wanted[id] : off[id];
	}

	/** The computer's clock was set back. What was noted before then moves with it, or it would wait for just as long. */
	function moveBack(by) {
		trip.since -= by;
		if (trip.notBefore) trip.notBefore -= by;
		if (job) job.next -= by;
		if (slowSince) slowSince -= by;
		poppedAt -= by;
		auraAt -= by;
		for (const id in arrived) arrived[id] -= by;
		for (const id in FAULTS) FAULTS[id] -= by;
		for (const one of spent) one.at -= by;
	}

	function tick(now) {
		const begin = performance.now();
		if (typeof Game === 'undefined' || !Game.ready || Game.timedout) return;
		if (now < clock) moveBack(clock - now);
		clock = now;
		attempt(noticeNewRun);
		if (!(FAULTS.auto_ascend > now)) attempt(ascension, 'auto_ascend');
		if (playing()) attempt(measure);
		attempt(sumUp);
		if (playing()) attempt(lowerVeil);
		if (!playing() || trip.phase !== 'home' || (many && !many.held)) return;  // nothing else happens on the way
		attempt(work);
		for (const task of TASKS) {
			if (!on(task.id) && !on(task.also)) continue;
			if (now < task.next && task.next - now <= task.every) continue;
			if (FAULTS[task.id] > now) continue;
			task.next = now + task.every;
			attempt(task.go, task.id);
			if (performance.now() - begin > 5 || trip.phase !== 'home') return;
		}
	}

	/** Plain reasons for what can't work now. The HUD locks those, so nothing is listed that starts to work by itself later. */
	function unavailable() {
		const why = {}, heavenly = name => 'Needs "' + name + '", a heavenly upgrade';
		if (typeof Game === 'undefined' || !Game.ready) return why;
		const unless = (fine, id, reason) => { if (!fine && !why[id]) why[id] = reason; };
		attempt(() => {
			const switcher = has('Season switcher'), dragon = found('A crumbly egg') || has('How to bake your dragon'), stage = values.auto_research;
			unless(has('Elder Pact') || stage === 'third', 'auto_elders', 'They only offer this after all of the research');
			for (const id of ['auto_wrinklers', 'auto_pop_shiny']) {
				unless(Game.elderWrath > 0 || feeding().length || (on('auto_research') && stage !== 'calm'), id, 'Wrinklers come once the elders are awake');
			}
			for (const id of ['auto_seasons', 'auto_season_home']) unless(switcher, id, heavenly('Season switcher'));
			unless(dragon, 'auto_dragon', heavenly('How to bake your dragon'));
			unless(has('Pet the dragon'), 'auto_pet', heavenly('Pet the dragon'));
			unless(dragon, 'auto_auras', heavenly('How to bake your dragon'));
			for (const id of ['auto_lumps', 'auto_lump_keep']) {
				unless(Game.canLumps(), id, 'Sugar lumps start at a billion cookies');
				unless(!challenge(), id, 'Not in a "Born again" run');
			}
			unless(vault, 'auto_ascend', 'There is no place for restore points');
			unless(switcher || found('Chocolate egg'), 'auto_egg', heavenly('Season switcher'));
			unless(has('Sugar craving'), 'auto_sugar_frenzy', heavenly('Sugar craving'));
			for (const id of Object.keys(ACTIONS)) unless(!obstacle(id), id, obstacle(id));
		});
		return why;
	}

	/** End a one-off job half-way. */
	function drop() {
		if (job) note('Stopped working on "' + job.wins + '"');
		job = null;
	}

	/** Nothing in the game was patched, so there is only unfinished business to drop. */
	function stop() {
		if (trip.phase === 'packing' || trip.phase === 'popping') trip = { phase: 'home', since: 0 };
		veilDown = false;  // the next game may be another one
		drop();
		attempt(() => sumUp());
	}

	return { tier: 'autopilot', catalogue: catalogue, presets: presets, apply: apply, act: act, tick: tick, unavailable: unavailable, drop: drop, stop: stop };
}
