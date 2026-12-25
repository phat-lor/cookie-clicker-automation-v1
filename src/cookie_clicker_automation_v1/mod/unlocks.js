// Opens up what the game makes you wait for, and shows what it hides.
// Actions change the save itself, so only the copy or a restore point can take them back. Switches and choices hold
// things in place while they are on, and stop() puts back what was there before.
// Checked against 2.053 and 2.058. The Steam game runs on Chromium 87, so nothing newer than that is used here.
function makeUnlocks(tell, vault) {
	const AS_IS = 'own';  // the choice that leaves the player's own alone

	// ---- What is on offer

	const item = (type, id, label, help, more) => Object.assign({ id: 'blatant_' + id, label: label, help: help, type: type }, more);
	const action = (id, label, help, confirm) => item('action', id, label, help, confirm && { confirm: confirm });
	const toggle = (id, label, help) => item('toggle', id, label, help, { default: false });
	const choice = (id, label, help, options, first) => item('choice', id, label, help, {
		default: first, options: options.map(option => ({ value: option[0], label: option[1] }))
	});
	const held = (id, label, help, options) => choice(id, label, help, [[AS_IS, 'As it is']].concat(options), AS_IS);

	const AMOUNTS = {
		thousand: [1e3, '1 thousand'], million: [1e6, '1 million'], billion: [1e9, '1 billion'],
		trillion: [1e12, '1 trillion'], quadrillion: [1e15, '1 quadrillion'], plenty: [1e17, '100 quadrillion']
	};
	const SEASONS = [
		['christmas', 'Christmas'], ['easter', 'Easter'], ['halloween', 'Halloween'], ['valentines', "Valentine's Day"],
		['fools', 'Business Day'], ['none', 'No season']
	];
	const GODS = [
		['asceticism', 'Holobore, asceticism'], ['decadence', 'Vomitrax, decadence'], ['ruin', 'Godzamok, ruin'],
		['ages', 'Cyclius, ages'], ['seasons', 'Selebrak, festivities'], ['creation', 'Dotjeiess, creation'],
		['labor', 'Muridal, labor'], ['industry', 'Jeremy, industry'], ['mother', 'Mokalsium, mother'],
		['scorn', 'Skruuia, scorn'], ['order', 'Rigidel, order'], ['none', 'Empty']
	];
	const PLANTS = [
		['bakerWheat', "Baker's wheat"], ['thumbcorn', 'Thumbcorn'], ['cronerice', 'Cronerice'], ['gildmillet', 'Gildmillet'],
		['clover', 'Ordinary clover'], ['goldenClover', 'Golden clover'], ['shimmerlily', 'Shimmerlily'],
		['elderwort', 'Elderwort'], ['bakeberry', 'Bakeberry'], ['chocoroot', 'Chocoroot'],
		['whiteChocoroot', 'White chocoroot'], ['whiteMildew', 'White mildew'], ['brownMold', 'Brown mold'],
		['meddleweed', 'Meddleweed'], ['whiskerbloom', 'Whiskerbloom'], ['chimerose', 'Chimerose'],
		['nursetulip', 'Nursetulip'], ['drowsyfern', 'Drowsyfern'], ['wardlichen', 'Wardlichen'], ['keenmoss', 'Keenmoss'],
		['queenbeet', 'Queenbeet'], ['queenbeetLump', 'Juicy queenbeet'], ['duketater', 'Duketater'],
		['crumbspore', 'Crumbspore'], ['doughshroom', 'Doughshroom'], ['glovemorel', 'Glovemorel'],
		['cheapcap', 'Cheapcap'], ['foolBolete', "Fool's bolete"], ['wrinklegill', 'Wrinklegill'],
		['greenRot', 'Green rot'], ['shriekbulb', 'Shriekbulb'], ['tidygrass', 'Tidygrass'], ['everdaisy', 'Everdaisy'],
		['ichorpuff', 'Ichorpuff']
	];
	const auras = Object.values(Game.dragonAuras || {}).filter(aura => aura.id > 0).map(aura => [aura.name, aura.dname || aura.name]);

	const GROUPS = {
		'Jump ahead': [
			action('jump_mid', 'Jump to mid game', 'A million prestige, with the buildings and upgrades that go with it.',
				'Jump to mid game? A lot goes up at once. Nothing you have goes down.'),
			action('jump_late', 'Jump to late game', 'Two trillion prestige, hundreds of every building and most upgrades.',
				'Jump to late game? Nearly everything goes up at once. Nothing you have goes down.')
		],
		'Upgrades': [
			action('upgrades_all', 'Every upgrade', 'Everything the other buttons here give, in one go.',
				'Get every upgrade for free? This also wakes the grandmas, so wrath cookies and wrinklers come along.'),
			action('upgrades_normal', 'Normal upgrades', 'Everything for buildings, clicking and cookies.', 'Get every normal upgrade for free?'),
			action('upgrades_kittens', 'All kittens', 'Every kitten upgrade, which bake more the more milk you have.'),
			action('upgrades_research', 'Grandma research', 'The whole lab, which also starts the grandmapocalypse.',
				'Finish all the research? The grandmas wake up, so wrath cookies and wrinklers come along.'),
			action('upgrades_seasonal', 'Seasonal cookies', "The cookies from Halloween, Christmas and Valentine's Day."),
			action('upgrades_eggs', 'Easter eggs', 'Every egg, common and rare.'),
			action('upgrades_santa', "Santa's gifts", "The festive hat, all the gifts and Santa's dominion."),
			action('upgrades_dragon', 'Dragon drops', 'The scale, claw, fang, teddy bear and dragon cookie.'),
			action('upgrades_rare', 'Rare drops', 'What garden plants and wrinklers leave behind now and then.'),
			action('upgrades_fortunes', 'Fortunes', 'Every upgrade that the news ticker can offer.')
		],
		'Buildings': [
			action('buildings_100', '100 of each', 'Every building at exactly 100.', 'Set every building to 100? Ones you have more of go down.'),
			action('buildings_300', '300 of each', 'Every building at exactly 300.', 'Set every building to 300? Ones you have more of go down.'),
			action('buildings_600', '600 of each', 'Every building at exactly 600.', 'Set every building to 600? Ones you have more of go down.'),
			action('levels_1', 'Level 1 for all', 'Opens all four minigames, without spending sugar lumps.'),
			action('levels_10', 'Level 10 for all', 'The full garden plot and the level 10 achievements.', 'Raise every building to level 10?'),
			action('levels_more', 'One more level for all', 'Goes beyond 10 as well.')
		],
		'Ascension': [
			choice('chips_amount', 'How much to add', 'For the next two buttons; 100 quadrillion chips buy every heavenly upgrade.',
				Object.keys(AMOUNTS).map(name => [name, AMOUNTS[name][1]]), 'million'),
			action('chips_add', 'Add heavenly chips', 'Chips to spend, without changing your prestige level.'),
			action('prestige_add', 'Add prestige levels', 'Each level adds 1% to what you bake, and brings a heavenly chip.', 'Add as many prestige levels as you picked above?'),
			action('heavenly_all', 'All heavenly upgrades', 'All of them for free, with the Shimmering veil off so the clicking goes on.',
				'Get every heavenly upgrade for free?'),
			action('slots', 'Fill permanent slots', 'Puts your most valuable upgrades in, for the next run.'),
			action('ascend', 'Ascend and come back', 'Ends this run and starts the next one at once.',
				'Ascend now? As always, cookies, buildings and upgrades start over, and you gain prestige.')
		],
		'Dragon, Santa and seasons': [
			action('dragon', 'Train the dragon fully', 'Without giving up any buildings.'),
			held('aura_first', 'First aura', 'Free, and your own comes back when you pick "As it is".', auras),
			held('aura_second', 'Second aura', 'Works next to the first one.', auras),
			action('santa', 'Santa at his last level', 'His gifts turn up in the store too.'),
			held('season', 'Season to play in', 'Free, and it lasts until you pick another.', SEASONS)
		],
		'Achievements': [
			action('achievements_normal', 'All normal achievements', 'They fill up your milk.',
				'Win every normal achievement? In your real game Steam can get them too, and it never takes them back.'),
			action('achievements_shadow', 'All shadow achievements', 'The odd ones, which give no milk.',
				'Win every shadow achievement? In your real game Steam can get them too, and it never takes them back.')
		],
		'Garden': [
			toggle('garden_grow', 'Plants grow at once', 'Anything that is planted or sprouts is ripe right away.'),
			toggle('garden_immortal', 'Plants never die', "No withering, and weeds can't take them over."),
			toggle('garden_fast', 'A growth step every second', 'Instead of every few minutes, and you can change the soil at any time.'),
			action('garden_seeds', 'All seeds', 'Opens the whole seed log.'),
			choice('garden_plant', 'Plant for a full plot', 'What the button "Fill the plot" plants.', PLANTS, 'bakerWheat'),
			action('garden_fill', 'Fill the plot', 'Every open tile, fully grown.', 'Fill the plot? What grows there now is harvested first.')
		],
		'Grimoire': [
			toggle('magic_full', 'Magic always full', 'Your magic meter never runs down.'),
			toggle('magic_free', 'Free spells', 'Every spell costs nothing.'),
			toggle('magic_safe', 'Spells never backfire', "Not even Gambler's Fever Dream."),
			toggle('fate_peek', 'Show the next ten fates', 'Lists, under the spells, what the next ten Hands of Fate would bring.')
		],
		'Stock market': [
			toggle('market_peek', 'Show hidden trends', 'Shows where each stock is heading, for how long, and the price it drifts back to.'),
			toggle('market_fees', 'No fees', 'Buying goods costs exactly their price.'),
			action('market_low', 'All prices low', 'Everything at $1, and it drifts back over time.'),
			action('market_high', 'All prices high', 'Everything at $1,000, and it drifts back over time.'),
			action('market_brokers', 'Every broker', 'As many as your grandmas allow.'),
			action('market_office', 'Best office', 'More room in the warehouses, and every loan.'),
			action('market_full', 'Full warehouses', 'As much of everything as fits, for free.')
		],
		'Pantheon': [
			toggle('swaps_full', 'Swaps always full', 'Move your spirits around as often as you like.'),
			held('god_diamond', 'Diamond slot', 'The strongest slot, and your own spirit comes back when you pick "As it is".', GODS),
			held('god_ruby', 'Ruby slot', 'The middle strength.', GODS),
			held('god_jade', 'Jade slot', 'The weakest of the three.', GODS)
		]
	};
	const catalogue = [].concat(...Object.keys(GROUPS).map(group => GROUPS[group].map(one => Object.assign({ group: group }, one))));
	const idsIn = group => GROUPS[group].map(one => one.id);

	const presets = [
		{
			id: 'blatant_easy_minigames', label: 'Easy minigames', help: 'All four minigames without waiting, costs or bad luck.',
			values: {
				blatant_garden_grow: true, blatant_garden_immortal: true, blatant_garden_fast: true, blatant_magic_full: true,
				blatant_magic_free: true, blatant_magic_safe: true, blatant_market_fees: true, blatant_swaps_full: true
			}
		},
		{
			id: 'blatant_see_everything', label: 'See everything', help: 'Shows what the market and your next spells will do.',
			values: { blatant_fate_peek: true, blatant_market_peek: true }
		},
		{
			id: 'blatant_best_build', label: 'Strongest build', help: 'The auras and spirits that bake the most next to steady clicking.',
			values: {  // by the game's own sums, without Holobore, who leaves as soon as a golden cookie is clicked
				blatant_aura_first: 'Radiant Appetite', blatant_aura_second: 'Breath of Milk',
				blatant_god_diamond: 'mother', blatant_god_ruby: 'industry', blatant_god_jade: 'labor'
			}
		}
	];

	// ---- Helpers

	let on = false;  // whether apply() was called and stop() wasn't
	let wanted = {};  // the player's switches and choices

	const say = text => tell({ type: 'note', kind: 'blatant', text: text });
	const cheating = yes => { if (vault && vault.cheating) vault.cheating(yes); };  // it keeps cheated achievements from Steam
	const upgrades = () => Object.values(Game.UpgradesById);
	const buildings = () => Object.values(Game.Objects);
	const owned = name => !!(Game.Upgrades[name] && Game.Upgrades[name].bought);
	const ascending = () => !!(Game.OnAscend || Game.AscendTimer > 0);
	const count = (n, what) => Beautify(n) + ' ' + what + (n === 1 ? '' : 's');

	// A part of the game that isn't as expected must not stop the rest.
	function attempt(job, otherwise) {
		try { return job(); } catch (problem) { return otherwise; }
	}

	// Without the pile of notes and sounds that hundreds of wins would bring.
	function quietly(job) {
		const popups = Game.popups, volume = Game.volume;
		Game.popups = 0;
		Game.volume = 0;
		try { return job(); } finally { Game.popups = popups; Game.volume = volume; }
	}

	function refresh() {
		Game.recalculateGains = 1;
		Game.storeToRefresh = 1;
		Game.upgradesToRebuild = 1;
	}

	// Why a building's minigame can't be used, or nothing if it can.
	function closed(name, what) {
		const me = Game.Objects[name];
		if (!me || !me.minigameUrl) return 'This version of the game has no ' + what + '.';
		if (Game.ascensionMode === 1) return 'Minigames are closed in Born again mode.';
		if (!(me.level > 0)) return 'The ' + what + ' opens when your ' + me.bplural + ' reach level 1.';
		if (Game.isMinigameReady(me)) return '';
		return me.minigameLoading ? 'The ' + what + ' is still loading.' : "The " + what + " didn't load. Restart the game to try again.";
	}
	const minigame = name => closed(name, name) ? null : Game.Objects[name].minigame;
	const garden = () => minigame('Farm'), market = () => minigame('Bank');
	const pantheon = () => minigame('Temple'), grimoire = () => minigame('Wizard tower');

	// ---- Upgrades

	const named = names => (names || []).map(name => Game.Upgrades[name]).filter(Boolean);

	function upgradeGroups() {
		const groups = {
			kittens: upgrades().filter(u => u.kitten && u.pool === '' && u.tier !== 'fortune'),
			research: named(['Bingo center/Research facility']).concat(upgrades().filter(u => u.pool === 'tech')),
			seasonal: named([].concat(Game.halloweenDrops, Game.heartDrops, Game.reindeerDrops)),
			eggs: named(Game.easterEggs),
			santa: named(['A festive hat'].concat(Game.santaDrops, "Santa's dominion")),
			dragon: named(['A crumbly egg', 'Dragon scale', 'Dragon claw', 'Dragon fang', 'Dragon teddy bear', 'Dragon cookie']),
			rare: upgrades().filter(u => u.lasting),
			fortunes: upgrades().filter(u => u.tier === 'fortune')
		};
		const special = new Set([].concat(...Object.values(groups)));
		groups.normal = upgrades().filter(u => (u.pool === '' || u.pool === 'cookie') && !special.has(u));
		groups.all = groups.normal.concat(...special);
		return groups;
	}

	function earn(list) {
		let n = 0;
		for (const upgrade of list) {
			if (upgrade.bought) continue;
			upgrade.earn();
			n++;
			if (upgrade.name === 'Shimmering veil') dropVeil();
		}
		// These two make some buildings free. The game only counts that when it loads a save or starts a run, and until then
		// it asks more for the next ones than it will afterwards.
		if (n && Game.ascensionMode !== 1) {
			for (const [name, kind, free] of [['Starter kit', 'Cursor', 10], ['Starter kitchen', 'Grandma', 5]]) {
				if (Game.Has(name)) Game.Objects[kind].free = Math.max(Game.Objects[kind].free, free);
			}
			Game.storeToRefresh = 1;
		}
		const next = Game.nextResearch && Game.UpgradesById[Game.nextResearch];
		if (next && next.bought) {
			Game.nextResearch = 0;
			Game.researchT = -1;
		}
		return n;
	}

	// The veil starts switched on, and the clicking waits for as long as it is up. Owning the switch with "on" in its
	// name is how the game notes that the veil is down.
	function dropVeil() {
		earn(named(['Shimmering veil [on]']));
		Game.Unlock('Shimmering veil [off]');
	}

	function takeUpgrades(group) {
		const n = earn(upgradeGroups()[group]);
		return n ? 'Got ' + count(n, 'upgrade') + ' for free.' : 'You already had all of these.';
	}

	// ---- Buildings

	// buyFree takes nothing, but only works with enough cookies in the bank.
	function addBuildings(me, n) {
		const bank = Game.cookies;
		Game.cookies = Number.MAX_VALUE;
		try { me.buyFree(n); } finally { Game.cookies = bank; }
		me.buyFunction();  // unlocks the upgrades and achievements that go with the new amount
	}

	function setBuildings(goal) {
		for (const me of buildings()) {
			if (me.amount > goal) me.sacrifice(me.amount - goal);
			else if (me.amount < goal) addBuildings(me, goal - me.amount);
		}
		return 'You have ' + goal + ' of every building now.';
	}

	// The game starts sugar lumps at a billion cookies. Without them its level and minigame buttons stay hidden.
	function startLumps() {
		if (Game.lumpsTotal > -1) return;
		Game.gainLumps(0);
		Game.lumpT = Date.now();
		Game.computeLumpType();
		if (Game.ascensionMode !== 1) Game.addClass('lumpsOn');
	}

	function raiseLevel(me, goal) {
		for (let left = goal - me.level; left > 0; left--) me.levelUp(true);
	}

	function raiseLevels(goal, more) {
		startLumps();
		for (const me of buildings()) raiseLevel(me, goal || me.level + more);
		return goal ? 'Every building is level ' + goal + ' or higher now.' : 'Every building went up a level.';
	}

	// ---- Ascension

	const SLOTS = ['I', 'II', 'III', 'IV', 'V'].map(n => 'Permanent upgrade slot ' + n);
	const MOST_PRESTIGE = 1e15;  // far beyond this, one level more is lost in rounding and the ascend meter breaks

	function addChips(amount) {
		Game.heavenlyChips += amount;
		return 'Added ' + count(amount, 'heavenly chip') + '.';
	}

	// Through the cookies of past runs, because the game works prestige out from those whenever it loads.
	function addPrestige(amount) {
		const before = Game.prestige, gained = Game.gainedPrestige;
		if (MOST_PRESTIGE - before < 1000) {  // the last few are lost in rounding
			say("That's as much prestige as the game can count.");
			return '';
		}
		const goal = Math.min(before + amount, MOST_PRESTIGE);
		Game.cookiesReset = Math.max(Game.cookiesReset, Game.HowManyCookiesReset(goal + 0.5));
		Game.EarnHeavenlyChips(0, true);
		Game.gainedPrestige = gained;  // otherwise the next ascension counts, even if it brings nothing
		return 'Added ' + count(Game.prestige - before, 'prestige level') + ', with a chip for each.';
	}

	function takeHeaven() {
		const n = earn(upgrades().filter(u => u.pool === 'prestige'));
		if (Game.OnAscend) Game.BuildAscendTree();
		return n ? 'Got ' + count(n, 'heavenly upgrade') + ' for free.' : 'You already had all of these.';
	}

	// The player's upgrades by how much CpS they add for their price, going by the game's own sums.
	// Dear ones count for more, because in a new run those take the longest to get back.
	function mostValuable() {
		const list = upgrades().filter(u => u.bought && !u.noPerm && (u.pool === '' || u.pool === 'cookie')).map(u => ({ upgrade: u }));
		Game.CalculateGains();
		const all = Game.unbuffedCps || 1;
		for (const one of list) {
			one.upgrade.bought = 0;
			try { Game.CalculateGains(); } finally { one.upgrade.bought = 1; }
			one.worth = Math.log(all / (Game.unbuffedCps || 1)) * Math.log10(one.upgrade.getPrice() + 10);
		}
		Game.CalculateGains();
		return list.filter(one => one.worth > 0).sort((a, b) => b.worth - a.worth).map(one => one.upgrade);
	}

	function fillSlots() {
		const open = [0, 1, 2, 3, 4].filter(n => owned(SLOTS[n])), best = mostValuable().slice(0, open.length);
		if (!best.length) {
			say('Get some upgrades first. The slots hold ones you own.');
			return '';
		}
		best.forEach((upgrade, n) => { Game.permanentUpgrades[open[n]] = upgrade.id; });
		if (Game.OnAscend) Game.BuildAscendTree();
		return 'In your permanent slots: ' + best.map(upgrade => upgrade.dname).join(', ') + '.';
	}

	// The game's own steps, with both animations at their last frame.
	function ascend() {
		const before = Game.prestige, veilDown = owned('Shimmering veil [on]');
		if (!Game.OnAscend) {
			if (!(Game.AscendTimer > 0)) Game.Ascend(1);
			Game.AscendTimer = Game.AscendDuration;
			Game.UpdateAscendIntro();
		}
		Game.Reincarnate(1);
		Game.ReincarnateTimer = Game.ReincarnateDuration;
		Game.UpdateReincarnateIntro();
		if (veilDown) dropVeil();
		return 'Ascended and came back with ' + count(Game.prestige - before, 'new prestige level') + '.';
	}

	// ---- Dragon and Santa

	function redrawPanel(name) {
		if (Game.specialTab === name) Game.ToggleSpecialMenu(1);
	}

	function trainDragon() {
		earn(named(['A crumbly egg']));  // without the egg the dragon doesn't show
		Game.dragonLevel = Game.dragonLevels.length - 1;
		Game.Unlock('Dragon cookie');
		Game.Win('Here be dragon');
		redrawPanel('dragon');
		return 'Your dragon is fully trained.';
	}

	function raiseSanta() {
		earn(named(['A festive hat']));
		Game.santaLevel = Game.santaLevels.length - 1;
		Game.Unlock(Game.santaDrops.concat("Santa's dominion"));
		Game.Win(['Coming to town', 'All hail Santa']);
		redrawPanel('santa');
		return 'Santa is at his last level.';
	}

	// ---- Achievements

	function winAll(pool) {
		const left = Object.values(Game.AchievementsById).filter(a => a.pool === pool && !a.won);
		Game.Win(left.map(a => a.name));
		return left.length ? 'Won ' + count(left.length, 'achievement') + '.' : 'You already had all of these.';
	}

	// ---- Things that are held in place

	// A held choice is put in place once. Whatever the player or the autopilot picks in the game after that stays.
	// Only a new run or a loaded save, which reset these things, make it come back.
	let kept = {}, season = null, gods = null;  // what the player had, and what is there instead: { own, ours }
	let latest = {}, fresh = false;  // which game this is, and whether it has just been loaded or started over

	function lookAround() {
		const copy = !!(vault && vault.sandboxed && vault.sandboxed()), run = [Game.fullDate, Game.startDate, copy].join();
		fresh = run !== latest.run || Game.vault !== latest.list;  // the game makes this list anew whenever it loads a save
		if (run !== latest.run) {  // what was noted about one game must never be put back into another
			kept = {};
			season = gods = null;
		}
		latest = { run: run, list: Game.vault };
	}

	// Keep one of the game's numbers at a value. Without a value the player's own comes back.
	function hold(name, value, changed) {
		const before = kept[name], letGo = value === undefined;
		if (letGo ? !before : before && before.ours === value && !fresh) return;
		const own = before && Game[name] === before.ours ? before.own : Game[name], next = letGo ? own : value;
		if (letGo) delete kept[name];
		else kept[name] = { own: own, ours: value };
		if (Game[name] === next) return;
		Game[name] = next;
		changed();
	}

	function holdAuras() {
		const id = wish => (Object.values(Game.dragonAuras).find(aura => aura.name === wish) || {}).id;
		const first = id(wanted.blatant_aura_first), second = id(wanted.blatant_aura_second);
		const changed = () => { refresh(); redrawPanel('dragon'); };
		hold('dragonAura', first, changed);
		hold('dragonAura2', second === first ? undefined : second, changed);  // the game never has the same one twice
	}

	const biscuits = () => Object.values(Game.seasons).map(one => one.triggerUpgrade);
	const readSeason = () => ({
		name: Game.season, left: Game.seasonT, uses: Game.seasonUses,
		biscuits: biscuits().map(b => ({ unlocked: b.unlocked, bought: b.bought, priceFunc: b.priceFunc }))
	});

	function writeSeason(was) {
		biscuits().forEach((b, n) => Object.assign(b, was.biscuits[n]));
		Game.season = was.name;
		Game.seasonT = was.left;
		Game.seasonUses = was.uses;
		Game.Objects.Grandma.redraw();
		refresh();
	}

	// The game's own way to switch, but without the bill, and without the other biscuits it puts in the store.
	function startSeason(name) {
		const next = readSeason();
		next.name = name;
		next.left = name ? Game.getSeasonDuration() : -1;
		biscuits().forEach((b, n) => {
			next.biscuits[n].bought = b.season === name ? 1 : 0;
			if (b.season === name) next.biscuits[n].unlocked = 1;
		});
		if (name) quietly(() => Game.seasons[name].triggerUpgrade.earn());
		writeSeason(next);
	}

	function holdSeason() {
		const wish = wanted.blatant_season, name = wish === 'none' ? '' : wish, mine = !!season && Game.season === season.ours;
		if (!wish || wish === AS_IS || name && !Game.seasons[name]) {
			if (mine) writeSeason(season.own);
			season = null;
			return;
		}
		if (!season || season.ours !== name || fresh) {
			const own = mine ? season.own : readSeason();
			if (Game.season !== name) startSeason(name);
			season = { own: own, ours: name };
		}
		if (Game.season === name && Game.seasonT > 0) Game.seasonT = Game.getSeasonDuration();  // it never runs out
	}

	function placeGods(M, want) {
		const key = id => Object.keys(M.gods).find(name => M.gods[name].id === id);
		want.forEach((id, slot) => { if (M.slot[slot] !== -1 && M.slot[slot] !== id) Game.forceUnslotGod(key(M.slot[slot])); });
		want.forEach((id, slot) => {
			const god = M.godsById[id];
			if (!god || M.slot[slot] === id) return;
			if (god.slot !== -1) Game.forceUnslotGod(key(id));
			M.slotGod(god, slot);
			document.getElementById('templeSlot' + slot).appendChild(document.getElementById('templeGod' + id));
		});
		refresh();
	}

	function holdGods(M) {
		const wishes = [wanted.blatant_god_diamond, wanted.blatant_god_ruby, wanted.blatant_god_jade];
		const fixed = wishes.map(wish => wish === 'none' ? -1 : M.gods[wish] ? M.gods[wish].id : undefined), wish = fixed.join();
		if (M.dragging || (gods ? gods.wish === wish && !fresh : wish === ',,')) return;
		const now = [0, 1, 2].map(slot => M.slot[slot]);
		const own = now.map((id, slot) => gods && id === gods.ours[slot] ? gods.own[slot] : id), want = own.slice();
		fixed.forEach((id, slot) => {
			if (id === undefined) return;
			const taken = id !== -1 && fixed.indexOf(id) < slot;  // a spirit can only be in one slot
			if (id !== -1 && !taken) want.forEach((other, n) => { if (other === id) want[n] = -1; });
			want[slot] = taken ? -1 : id;
		});
		if (want.join() !== now.join()) placeGods(M, want);
		gods = wish === ',,' ? null : { wish: wish, own: own, ours: want };
	}

	// In 2.053 a stray slot stays behind when a spirit takes the place of another, and then the game can't load a save.
	function tidySlots() {
		const temple = Game.Objects.Temple, slot = temple && temple.minigame && temple.minigame.slot;
		if (slot) delete slot[-1];
	}

	// ---- Things in the game that are different while a switch is on

	let changes = [];  // { id, owner, name, had, was, ours, born }

	// Change one thing for as long as a switch is on. The game makes a minigame's functions anew when a save is wiped.
	// Its init is one of them, so that tells whether ours went with the old ones.
	function change(id, owner, name, make) {
		if (!wanted[id] || changes.some(one => one.owner === owner && one.name === name && one.born === owner.init)) return;
		const was = owner[name], other = make(was);
		const ours = typeof other === 'function' ? function () { return (wanted[id] ? other : was).apply(this, arguments); } : other;
		changes.push({ id: id, owner: owner, name: name, had: name in owner, was: was, ours: ours, born: owner.init });
		owner[name] = ours;
	}

	function undoChanges() {
		for (const one of changes) {
			if (wanted[one.id] || one.owner[one.name] !== one.ours) continue;
			if (one.had) one.owner[one.name] = one.was;
			else delete one.owner[one.name];
		}
		changes = changes.filter(one => wanted[one.id]);
	}

	// ---- Garden

	function eachTile(M, job) {
		for (let y = 0; y < 6; y++) for (let x = 0; x < 6; x++) if (M.isTileUnlocked(x, y)) job(x, y, M.plot[y][x]);
	}

	function redrawPlot(M) {
		M.computeBoostPlot();
		M.toRebuild = true;
		M.toCompute = true;
	}

	function growPlants(M) {
		let grown = false;
		eachTile(M, (x, y, tile) => {
			const plant = M.plantsById[tile[0] - 1];
			if (!plant || tile[1] >= plant.mature) return;
			tile[1] = Math.ceil(plant.mature);
			grown = true;
		});
		if (grown) redrawPlot(M);
	}

	function tendGarden(M, now) {
		// The game already knows immortal plants, so this makes all of them so.
		for (const plant of M.plantsById) if (!plant.immortal) change('blatant_garden_immortal', plant, 'immortal', () => 1);
		if (wanted.blatant_garden_grow) growPlants(M);
		if (!wanted.blatant_garden_fast) return;
		if (M.nextSoil > now) M.nextSoil = now;
		if (M.nextStep > now + 1000) M.nextStep = now + 1000;
	}

	function takeSeeds(M) {
		const n = Object.values(M.plants).filter(plant => M.unlockSeed(plant)).length;
		return n ? 'Got ' + count(n, 'seed') + '.' : 'You already had every seed.';
	}

	function fillPlot(M) {
		const plant = M.plants[wanted.blatant_garden_plant];
		if (!plant) return '';
		M.harvestAll();
		eachTile(M, (x, y) => { M.plot[y][x] = [plant.id + 1, Math.ceil(plant.mature)]; });
		redrawPlot(M);
		return 'Your plot is full of ' + plant.name.toLowerCase() + '.';
	}

	// ---- Grimoire

	const FATES = {
		'multiply cookies': 'Lucky', 'blood frenzy': 'Elder frenzy', 'ruin cookies': 'Ruin', 'free sugar lump': 'Sugar lump',
		'cookie storm drop': 'Storm drop', 'blab': 'Nothing'
	};
	let fateBox = null, fateKey = '';

	// Casts the game's own spell ten times over, with the dice it will use, but with a stand-in for the golden cookie.
	// The stand-in uses up as many random numbers as a real one. How many depends on the season and the version.
	function nextFates(M, spell) {
		const real = Game.shimmer, chime = Game.chimeType, list = [];
		let made = null;
		Game.shimmer = function (type, how) {
			Object.assign(this, { type: type, l: document.createElement('div'), x: 0, y: 0, id: 0, force: '', forceObj: how || 0, noCount: 1 });
			Game.shimmerTypes[type].initFunc(this);
			made = this;
		};
		Game.chimeType = 0;
		try {
			for (let n = 0; n < 10; n++) {
				made = null;
				Math.seedrandom(Game.seed + '/' + (M.spellsCastTotal + n));
				const good = !spell.fail || Math.random() < 1 - M.getFailChance(spell);
				if (good) spell.win(); else spell.fail();
				list.push({ good: good, what: made ? made.force : '' });
			}
		} finally {
			Game.shimmer = real;
			Game.chimeType = chime;
			Math.seedrandom();
		}
		return list;
	}

	function showFates(M) {
		const spell = M.spells['hand of fate'], place = document.getElementById('grimoireContent');
		if (!spell || !place) return;
		if (!fateBox || !fateBox.isConnected) {
			fateBox = document.createElement('div');
			fateBox.style.cssText = 'margin:10px auto 4px;max-width:560px;padding:6px 10px;border-radius:8px;background:rgba(0,0,0,0.65);'
				+ 'color:rgba(255,255,255,0.8);font-size:11px;line-height:18px;text-align:center;text-shadow:0px 1px 1px #000;';
			place.appendChild(fateBox);
			fateKey = '';
		}
		// Everything the outcome depends on
		const key = [
			Game.seed, M.spellsCastTotal, !!spell.fail, M.getFailChance(spell), Game.season, !!Game.hasBuff('Dragonflight'), Game.BuildingsOwned >= 10
		].join();
		if (key === fateKey) return;
		fateKey = key;
		const name = what => FATES[what] || what.charAt(0).toUpperCase() + what.slice(1);
		fateBox.innerHTML = 'Next fates if you only cast Force the Hand of Fate. Red ones backfire.<br>' + quietly(() => nextFates(M, spell)).map((fate, n) =>
			'<span style="white-space:nowrap;margin:0px 5px;">' + (n + 1) + '. <b style="color:' + (fate.good ? '#8f8' : '#f88') + ';">'
			+ name(fate.what) + '</b></span>').join(' ');
	}

	function hideFates() {
		if (fateBox) fateBox.remove();
		fateBox = null;
	}

	function tendGrimoire(M) {
		for (const spell of M.spellsById) {
			for (const cost of ['costMin', 'costPercent']) change('blatant_magic_free', spell, cost, () => 0);
			if (!spell.fail) continue;
			change('blatant_magic_safe', spell, 'fail', () => 0);  // a spell without a way to fail always works
			change('blatant_magic_safe', spell, 'failDesc', () => '');
		}
		if (wanted.blatant_magic_full && M.magic < M.magicM) M.magic = M.magicM;
		if (wanted.blatant_fate_peek) showFates(M);
	}

	// ---- Stock market

	// By the number the game gives them
	const TRENDS = [['stable', '#fff'], ['slow rise', '#8f8'], ['slow fall', '#f88'], ['fast rise', '#3f3'], ['fast fall', '#f44'], ['chaotic', '#fc6']];
	let trendLines = [];

	function showTrends(M) {
		for (const good of M.goodsById) {
			let line = trendLines[good.id];
			if (!line || !line.isConnected) {
				if (!good.l) continue;
				line = trendLines[good.id] = document.createElement('div');
				line.style.cssText = 'padding:2px 0px 3px;font-size:10px;line-height:12px;text-shadow:0px 1px 1px #000;';
				good.l.appendChild(line);
			}
			const trend = TRENDS[good.mode] || ['?', '#fff'], minutes = Math.max(1, Math.round(good.dur * M.secondsPerTick / 60));
			const left = minutes < 90 ? minutes + ' min' : Math.round(minutes / 60) + ' h';
			const text = '<b style="color:' + trend[1] + ';">' + trend[0] + '</b> for ' + left + '<br>rests at $' + Math.round(M.getRestingVal(good.id));
			if (line.shown !== text) line.innerHTML = line.shown = text;
		}
	}

	function hideTrends() {
		trendLines.forEach(line => line.remove());
		trendLines = [];
	}

	// Brokers bring the fee down, and with enough of them it is gone.
	function withoutFee(M, job) {
		const brokers = M.brokers;
		M.brokers = 1e9;
		try { return job(); } finally { M.brokers = brokers; }
	}

	function tendMarket(M) {
		change('blatant_market_fees', M, 'buyGood', buy => function () { return withoutFee(M, () => buy.apply(this, arguments)); });
		change('blatant_market_fees', M, 'tradeTooltip', tooltip => function () {
			const draw = tooltip.apply(this, arguments);
			return () => withoutFee(M, draw);
		});
		if (wanted.blatant_market_peek) showTrends(M);
	}

	function setPrices(M, price) {
		for (const good of M.goodsById) {
			good.val = good.vals[0] = price;
			good.d = 0;
			good.last = 0;  // so that it can be bought and sold right away
		}
		M.checkGraphScale();
		M.toRedraw = 2;
		return 'Everything on the market costs $' + Beautify(price) + ' now.';
	}

	function hireBrokers(M) {
		M.brokers = Math.max(M.brokers, M.getMaxBrokers());
		return 'You have ' + count(M.brokers, 'broker') + '.';
	}

	function bestOffice(M) {
		M.officeLevel = M.offices.length - 1;
		Game.Win('Pyramid scheme');
		M.toRedraw = 2;
		return 'Your office is a ' + M.offices[M.officeLevel].name + ' now.';
	}

	// Buys through the game at a price of nothing, so that the achievements for it come along.
	function fillWarehouses(M) {
		for (const good of M.goodsById) {
			const val = good.val, room = M.getGoodMaxStock(good) - good.stock;
			if (!(room > 0) || !(good.building.highest > 0)) continue;
			good.val = 0;
			good.last = 0;
			try { M.buyGood(good.id, room); } finally { good.val = val; }
			good.last = 0;
		}
		M.toRedraw = 2;
		return 'Your warehouses are full.';
	}

	// ---- Jumping ahead

	// What a player has about the time a single building or upgrade may cost `worth` cookies.
	const STAGES = {
		mid: {
			name: 'mid game', worth: 1e27, runs: 5, golden: 100, lumps: 10, minigames: 5, others: 1, seeds: 12,
			groups: ['normal', 'kittens', 'santa']
		},
		late: {
			name: 'late game', worth: 1e46, runs: 25, golden: 1000, lumps: 100, minigames: 10, others: 6, seeds: 99,
			groups: ['normal', 'kittens', 'santa', 'seasonal', 'eggs', 'dragon', 'rare']
		}
	};
	let later = [];  // jobs that wait until a minigame has loaded

	// Whether it is affordable, and there are enough of the buildings it needs.
	function fits(upgrade, worth) {
		const tier = Game.Tiers[upgrade.tier], needs = upgrade.unlockAt && upgrade.unlockAt.require;
		if (upgrade.getPrice() > worth || needs && !owned(needs) && !Game.HasAchiev(needs)) return false;
		if (!tier) return true;
		return (!tier.req || owned(tier.req)) && [upgrade.buildingTie, upgrade.buildingTie1, upgrade.buildingTie2]
			.every(me => !me || me.amount >= tier.unlock);
	}

	function jumpInHeaven(stage) {
		const prestige = Math.round(Game.HowMuchPrestige(stage.worth * 1000));
		if (Game.prestige < prestige) addPrestige(prestige - Game.prestige);
		const list = upgrades().filter(u => u.pool === 'prestige' && !u.bought && u.getPrice() <= prestige / 10);
		const cost = Math.min(Game.heavenlyChips, list.reduce((sum, u) => sum + u.getPrice(), 0));
		Game.heavenlyChips -= cost;
		Game.heavenlyChipsSpent += cost;
		earn(list);
	}

	function jumpInBuildings(stage) {
		startLumps();
		for (const me of buildings()) {
			const goal = Math.floor(Math.log(stage.worth / me.basePrice) / Math.log(Game.priceIncrease) / 10) * 10;
			if (goal > me.amount) addBuildings(me, goal - me.amount);
			raiseLevel(me, me.minigameUrl ? stage.minigames : stage.others);
		}
		later.push({ find: garden, job: M => Object.values(M.plants).slice(0, stage.seeds).forEach(plant => M.unlockSeed(plant)) });
	}

	function jump(stage) {
		Game.resets = Math.max(Game.resets, stage.runs);  // in a first run, this many cookies would win speed achievements
		Game.goldenClicks = Math.max(Game.goldenClicks, stage.golden);
		Game.handmadeCookies = Math.max(Game.handmadeCookies, stage.worth / 100);
		Game.cookiesEarned = Math.max(Game.cookiesEarned, stage.worth * 100);
		Game.cookies = Math.max(Game.cookies, stage.worth * 10);
		jumpInHeaven(stage);
		jumpInBuildings(stage);
		if (Game.lumps < stage.lumps) Game.gainLumps(stage.lumps - Game.lumps);
		raiseSanta();
		const groups = upgradeGroups();
		for (const name of stage.groups) earn(groups[name].filter(u => fits(u, stage.worth)));
		earn(named(['A crumbly egg']));
		while (Game.dragonLevel < Game.dragonLevels.length - 1 && Game.dragonLevels[Game.dragonLevel].cost()) Game.dragonLevel++;
		if (Game.dragonLevel === Game.dragonLevels.length - 1) trainDragon();
		return 'Welcome to ' + stage.name + ', with ' + count(Game.prestige, 'prestige level') + '.';
	}

	// ---- The part itself

	const amount = () => AMOUNTS[wanted.blatant_chips_amount][0];
	const ACTIONS = {
		jump_mid: () => jump(STAGES.mid), jump_late: () => jump(STAGES.late),
		buildings_100: () => setBuildings(100), buildings_300: () => setBuildings(300), buildings_600: () => setBuildings(600),
		levels_1: () => raiseLevels(1), levels_10: () => raiseLevels(10), levels_more: () => raiseLevels(0, 1),
		chips_add: () => addChips(amount()), prestige_add: () => addPrestige(amount()), heavenly_all: takeHeaven, slots: fillSlots, ascend: ascend,
		dragon: trainDragon, santa: raiseSanta,
		achievements_normal: () => winAll('normal'), achievements_shadow: () => winAll('shadow'),
		garden_seeds: () => takeSeeds(garden()), garden_fill: () => fillPlot(garden()),
		market_low: () => setPrices(market(), 1), market_high: () => setPrices(market(), 1000), market_brokers: () => hireBrokers(market()),
		market_office: () => bestOffice(market()), market_full: () => fillWarehouses(market())
	};
	idsIn('Upgrades').forEach(id => { ACTIONS[id.slice(8)] = () => takeUpgrades(id.slice(17)); });
	const WHILE_ASCENDING = ['chips_add', 'prestige_add', 'heavenly_all', 'slots', 'ascend'].map(name => 'blatant_' + name);
	const actions = catalogue.filter(one => one.type === 'action').map(one => one.id);

	function unavailable() {
		const reasons = {};
		const mark = (ids, why) => { if (why) ids.forEach(id => { reasons[id] = reasons[id] || why; }); };
		mark(idsIn('Garden'), closed('Farm', 'garden'));
		mark(idsIn('Grimoire'), closed('Wizard tower', 'grimoire'));
		mark(idsIn('Stock market'), closed('Bank', 'stock market'));
		mark(idsIn('Pantheon'), closed('Temple', 'pantheon'));
		mark(['blatant_slots'], SLOTS.some(owned) ? '' : 'You have no permanent slots yet.');
		mark(idsIn('Jump ahead'), Game.ascensionMode === 1 ? 'Not in Born again mode, where prestige counts for nothing.' : '');
		mark(actions.filter(id => !WHILE_ASCENDING.includes(id)), ascending() ? 'Come back from ascending first.' : '');
		return reasons;
	}

	function act(id) {
		if (!on || !actions.includes(id)) return false;
		return attempt(() => {
			if (unavailable()[id]) return false;
			cheating(true);
			const done = quietly(ACTIONS[id.slice(8)]);
			refresh();
			if (done) say(done);
			return !!done;
		}, false);
	}

	// Whether any switch or held choice is on. The other choices only go with a button.
	const inUse = () => catalogue.some(one => one.type === 'toggle' ? wanted[one.id]
		: one.default === AS_IS && wanted[one.id] !== undefined && wanted[one.id] !== AS_IS);

	// Let go of everything that is no longer wanted.
	function letGo() {
		attempt(undoChanges);
		if (!wanted.blatant_fate_peek) hideFates();
		if (!wanted.blatant_market_peek) hideTrends();
	}

	const using = (find, job) => attempt(() => { const M = find(); if (M) job(M); });

	function keepUp(now) {
		attempt(lookAround);
		attempt(holdAuras);
		attempt(holdSeason);
		using(pantheon, holdGods);
		using(pantheon, M => { if (wanted.blatant_swaps_full && M.swaps < 3) M.swaps = 3; });
		using(garden, M => tendGarden(M, now));
		using(grimoire, tendGrimoire);
		using(market, tendMarket);
		later = later.filter(task => !attempt(() => { const M = task.find(); if (M) task.job(M); return !!M; }, true));
	}

	function apply(values) {
		on = true;
		wanted = Object.assign({}, values);
		if (inUse()) attempt(() => cheating(true));
		letGo();
		keepUp(Date.now());
	}

	function tick(now) {
		if (on) keepUp(now);
	}

	function stop() {
		if (!on) return;
		wanted = {};
		later = [];
		letGo();
		keepUp(0);  // with nothing wanted any more, everything goes back
		attempt(tidySlots);
		attempt(() => cheating(false));
		on = false;
	}

	return {
		tier: 'blatant', catalogue: catalogue, presets: presets, apply: apply, act: act, tick: tick,
		unavailable: () => attempt(unavailable, {}), stop: stop
	};
}
