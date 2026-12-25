// The information layer: short cards with what a careful player could work out from the screen, the statistics and
// public formulas. Nothing here is a hidden mode or the result of something that is still up to chance.
// It only reads. Tooltips and descriptions are never asked for, because some of them reseed the game's dice.
// A card's value makes sense by itself, and its countdown (`until`) is never repeated in the text.
// Ids name a place, such as the next building goal, so a player can pin a card and it stays useful.
function makeInsight() {
	'use strict';
	const MINUTE = 60, HOUR = 3600, DAY = 86400;
	const LONGEST = 26;  // letters in a label or a value, for a panel about 300 pixels wide

	// What is unlocked at which number: [number, achievement, upgrade].
	const CURSORS = [
		[1, 'Click', 'Reinforced index finger'], [2, 'Double-click'], [10, '', 'Ambidextrous'], [25, '', 'Thousand fingers'],
		[50, 'Mouse wheel', 'Million fingers'], [100, 'Of Mice and Men', 'Billion fingers'], [150, '', 'Trillion fingers'],
		[200, 'The Digital', 'Quadrillion fingers'], [250, '', 'Quintillion fingers'], [300, 'Extreme polydactyly', 'Sextillion fingers'],
		[350, '', 'Septillion fingers'], [400, 'Dr. T', 'Octillion fingers'], [450, '', 'Nonillion fingers'],
		[500, 'Thumbs, phalanges, metacarpals', 'Decillion fingers'], [550, '', 'Undecillion fingers'],
		[600, 'With her finger and her thumb'], [700, 'Gotta hand it to you'], [800, 'The devil\'s workshop'],
		[900, 'All on deck'], [1000, 'A round of applause']
	];
	const GOLDEN = [
		[1, 'Golden cookie'], [7, 'Lucky cookie', 'Lucky day'], [27, 'A stroke of luck', 'Serendipity'], [77, 'Fortune', 'Get lucky'],
		[777, 'Leprechaun'], [7777, 'Black cat\'s paw'], [27777, 'Seven horseshoes']
	];
	const REINDEER = [[1, 'Oh deer'], [50, 'Sleigh of hand'], [200, 'Reindeer sleigher']];
	const WRINKLERS = [[1, 'Itchscratcher'], [50, 'Wrinklesquisher'], [200, 'Moistburster']];
	const BUILDINGS = [
		[100, 'Builder'], [500, 'Architect'], [1000, 'Engineer'], [2500, 'Lord of Constructs'], [5000, 'Grand design'],
		[7500, 'Ecumenopolis'], [10000, 'Myriad']
	];
	const UPGRADES = [
		[20, 'Enhancer'], [50, 'Augmenter'], [100, 'Upgrader'], [200, 'Lord of Progress'], [300, 'The full picture'],
		[400, 'When there\'s nothing left to add'], [500, 'Kaizen'], [600, 'Beyond quality'], [700, 'Oft we mar what\'s well']
	];
	const CLICKED = [
		[1e3, 'Clicktastic', 'Plastic mouse'], [1e5, 'Clickathlon', 'Iron mouse'], [1e7, 'Clickolympics', 'Titanium mouse'],
		[1e9, 'Clickorama', 'Adamantium mouse'], [1e11, 'Clickasmic', 'Unobtainium mouse'], [1e13, 'Clickageddon', 'Eludium mouse'],
		[1e15, 'Clicknarok', 'Wishalloy mouse'], [1e17, 'Clickastrophe', 'Fantasteel mouse'], [1e19, 'Clickataclysm', 'Nevercrack mouse'],
		[1e21, 'The ultimate clickdown', 'Armythril mouse'], [1e23, 'All the other kids with the pumped up clicks', 'Technobsidian mouse'],
		[1e25, 'One...more...click...', 'Plasmarble mouse'], [1e27, 'Clickety split', 'Miraculite mouse'],
		[1e29, 'Ain\'t that a click in the head', 'Aetherice mouse'], [1e31, 'What\'s not clicking', 'Omniplast mouse']
	];
	const OF_EVERYTHING = [
		[1, 'One with everything'], [100, 'Centennial', 'Milk chocolate butter biscuit'],
		[150, 'Centennial and a half', 'Dark chocolate butter biscuit'], [200, 'Bicentennial', 'White chocolate butter biscuit'],
		[250, 'Bicentennial and a half', 'Ruby chocolate butter biscuit'], [300, 'Tricentennial', 'Lavender chocolate butter biscuit'],
		[350, 'Tricentennial and a half', 'Synthetic chocolate green honey butter biscuit'],
		[400, 'Quadricentennial', 'Royal raspberry chocolate butter biscuit'],
		[450, 'Quadricentennial and a half', 'Ultra-concentrated high-energy chocolate butter biscuit'],
		[500, 'Quincentennial', 'Pure pitch-black chocolate butter biscuit'], [550, 'Quincentennial and a half', 'Cosmic chocolate butter biscuit'],
		[600, 'Sexcentennial', 'Butter biscuit (with butter)'], [650, 'Sexcentennial and a half', 'Everybutter biscuit'],
		[700, 'Septcentennial', 'Personal biscuit']
	];
	const GRANDMAS = [[7, 'Elder'], [14, 'Veteran']];
	const KITTENS = [[10, 'Jellicles']];
	const HANDS = [[777, 'The elder scrolls']];
	const LUMPS = [[7, 'Dude, sweet'], [30, 'Sugar rush'], [365, 'Year\'s worth of cavities']];
	const SPELLS = [[9, 'Bibbidi-bobbidi-boo'], [99, 'I\'m the wiz'], [999, 'A wizard is you']];
	const HARVESTS = [[100, 'Botany enthusiast'], [1000, 'Green, aching thumb']];
	const MILK = [
		[13, '', 'Kitten helpers'], [25, '', 'Kitten workers'], [50, '', 'Kitten engineers'], [75, '', 'Kitten overseers'],
		[100, '', 'Kitten managers'], [125, '', 'Kitten accountants'], [150, '', 'Kitten specialists'], [175, '', 'Kitten experts'],
		[200, '', 'Kitten consultants'], [225, '', 'Kitten assistants to the regional manager'], [250, '', 'Kitten marketeers'],
		[275, '', 'Kitten analysts'], [300, '', 'Kitten executives'], [325, '', 'Kitten admins'], [350, '', 'Kitten strategists']
	];

	// What clicking is made of.
	const DOUBLES = ['Reinforced index finger', 'Carpal tunnel prevention cream', 'Ambidextrous'];
	const FINGERS = { 'Million fingers': 5, 'Billion fingers': 10 };
	for (const n of ['Trillion', 'Quadrillion', 'Quintillion', 'Sextillion', 'Septillion', 'Octillion', 'Nonillion', 'Decillion', 'Undecillion']) {
		FINGERS[n + ' fingers'] = 20;
	}
	FINGERS['Unshackled cursors'] = 25;
	const MICE = CLICKED.map(step => step[2]).concat('Fortune #104');

	const EFFECTS = {  // running effects that aren't a plain multiplier: [value, help, tone]
		'Cookie storm': ['cookies everywhere', 'Each small cookie pays 1 to 7 minutes of production.', 'good'],
		'Sugar blessing': ['more golden cookies', 'Golden cookies come 10% more often.', 'good'],
		'Everything must go': ['buildings 5% off', 'A good moment to buy buildings.', 'good'],
		'Crafty pixies': ['buildings 2% off', 'A good moment to buy buildings.', 'good'],
		'Nasty goblins': ['buildings 2% dearer', 'Buildings can wait until this is over.', 'warn'],
		'Haggler\'s luck': ['upgrades 2% off', 'A good moment to buy upgrades.', 'good'],
		'Haggler\'s misery': ['upgrades 2% dearer', 'Upgrades can wait until this is over.', 'warn'],
		'Magic adept': ['spells rarely fail', 'Spells backfire ten times less.', 'good'],
		'Magic inept': ['spells often fail', 'Spells backfire five times more.', 'warn'],
		'Gifted out': ['no gifts for now', 'Then you can send or open the next one.', null]
	};
	const LUMP_TYPES = {
		1: ['bifurcated', 'Half of these give two lumps.'],
		2: ['golden', 'Gives 2 to 7 lumps, up to a day of cookies, and 10% more golden cookies for a day.'],
		3: ['meaty', 'Gives 0 to 2 lumps.'],
		4: ['caramelized', 'Gives 1 to 3 lumps and ends the wait for the next minigame refill.']
	};
	const SEASON_DROPS = [
		// id, label, list in the game, season, whether the player knows about it yet, where they come from
		['santa_gifts', 'Santa\'s gifts', 'santaDrops', 'christmas', () => has('A festive hat'), 'Santa brings one with every form.'],
		['reindeer_cookies', 'Reindeer cookies', 'reindeerDrops', 'christmas', () => Game.reindeerClicked > 0, 'Reindeer drop them now and then.'],
		['halloween_cookies', 'Halloween cookies', 'halloweenDrops', 'halloween', () => Game.wrinklersPopped > 0, 'Wrinklers drop them during Halloween.'],
		['heart_biscuits', 'Heart biscuits', 'heartDrops', 'valentines', () => false, 'They go on sale one after another on Valentine\'s day.'],
		['easter_eggs', 'Easter eggs', 'easterEggs', 'easter', () => won('The hunt is on'), 'Golden cookies and wrinklers drop them at Easter.']
	];
	const DRAGON_DROPS = ['Dragon scale', 'Dragon claw', 'Dragon fang', 'Dragon teddy bear'];
	const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

	// ---------------------------------------------------------------- Asking the game

	const has = name => !!Game.Has(name);
	const won = name => !!Game.HasAchiev(name);
	const found = name => !!(Game.HasUnlocked(name) || Game.Has(name));
	const buildings = () => Object.values(Game.Objects);
	const buffs = () => Object.values(Game.buffs).filter(Boolean);
	const aura = name => Game.auraMult(name);
	const god = name => (Game.hasGod && Game.hasGod(name)) || 0;
	const lumpsGrow = () => Game.canLumps() && Game.lumpsTotal > -1 && Game.ascensionMode !== 1;

	/** A building's minigame, once the player has unlocked it. */
	function minigame(name) {
		const me = Game.Objects[name];
		return Game.ascensionMode !== 1 && Game.isMinigameReady(me) ? me.minigame : null;
	}

	// ---------------------------------------------------------------- Numbers and words

	/** A number the way the game writes it, but with three digits, because the panel is narrow. */
	function num(n) {
		const size = Math.abs(n);
		if (size < 1e6) return Beautify(n, size < 100 ? 1 : 0);
		if (Game.prefs.format && size >= 1e9) return n.toPrecision(3);  // the game itself does this from 1e21
		return Beautify(Number(n.toPrecision(3)));
	}

	const times = n => 'x' + Beautify(n, n < 10 ? 2 : n < 100 ? 1 : 0).replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
	const percent = share => Math.floor(share * 100 + 1e-9) + '%';
	const every = seconds => seconds === MINUTE ? 'every minute' : 'every ' + span(seconds);
	const many = (n, one, more) => num(n) + ' ' + (n === 1 ? one : more || one + 's');

	/** A length of time in at most two parts. */
	function span(seconds) {
		const all = Math.max(0, Math.round(seconds));
		const two = (big, bigName, small, smallName) => big + bigName + (small ? ' ' + small + smallName : '');
		if (all < MINUTE) return all + ' s';
		if (all < 10 * MINUTE) return two(Math.floor(all / MINUTE), ' min', all % MINUTE, ' s');
		if (all < HOUR) return Math.round(all / MINUTE) + ' min';
		if (all < DAY) return two(Math.floor(all / HOUR), ' h', Math.floor(all % HOUR / MINUTE), ' min');
		return two(Math.floor(all / DAY), ' d', Math.floor(all % DAY / HOUR), ' h');
	}

	/** Text from the game without its markup. */
	function plain(text) {
		const bare = String(text).replace(/<[^>]*>/g, '');
		if (!bare.includes('&')) return bare;
		if (!plain.box) plain.box = document.createElement('textarea');
		plain.box.innerHTML = bare;
		return plain.box.value;
	}

	const cut = text => text.length > LONGEST ? text.slice(0, LONGEST - 1).trim() + '\u2026' : text;
	const brief = (text, rest) => (text + rest).length > LONGEST ? text : text + rest;  // the rest only if there is room
	const list = names => names.length > 1 ? names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1] : names.join('');

	const card = (id, group, label, value, more) => Object.assign(
		{ id, group, label: cut(label), value: cut(value), progress: null, until: null, tone: null, help: '' }, more);

	// ---------------------------------------------------------------- What happened lately

	let now = 0;
	let run = '';
	let notes = [];  // totals every five seconds, for the last quarter of an hour
	let minute = null, usual = null, whole = null;  // what happened in the last minute, before it, and in all of it
	let pace = 0;  // cookies a second to expect
	let discount = 1;  // what buildings cost compared to their list price
	let wares = [], planted = [];  // the upgrades on sale, and what grows in the garden

	function between(from, to) {
		const seconds = (to.time - from.time) / 1000;
		return { seconds, baked: to.baked - from.baked, byHand: to.byHand - from.byHand, clicks: to.clicks - from.clicks };
	}

	/** Note the totals. A break, another run or another save starts over. */
	function remember() {
		const here = { time: now, baked: Game.cookiesEarned, byHand: Game.handmadeCookies, clicks: Game.cookieClicks };
		const last = notes[notes.length - 1], life = Game.seed + Game.startDate;
		if (life !== run || (last && (now < last.time || now - last.time > 90000 || here.baked < last.baked * 0.999))) notes = [];
		run = life;
		if (!notes.length || now - notes[notes.length - 1].time >= 4900) notes.push(here);
		while (now - notes[0].time > 16 * MINUTE * 1000) notes.shift();
		let start = notes.length - 1;
		while (start > 0 && now - notes[start].time < 59500) start--;
		minute = between(notes[start], here);
		usual = between(notes[0], notes[start]);
		whole = between(notes[0], here);
	}

	/** How many times more a click pays than it would without the running effects. */
	function clickBoost() {
		const hand = buffs().reduce((all, buff) => all * (buff.multClick === undefined ? 1 : buff.multClick), 1);
		let fingers = has('Thousand fingers') ? 0.1 : 0;
		for (const name in FINGERS) if (has(name)) fingers *= FINGERS[name];
		const others = buildings().reduce((all, me) => all + (me.id ? me.amount : 0), 0);
		const fixed = Math.pow(2, DOUBLES.filter(has).length) + fingers * others;
		const follows = MICE.filter(has).length * 0.01;
		return hand * (fixed + follows * Game.cookiesPs) / (fixed + follows * Game.unbuffedCps);
	}

	/** Steady production and clicking, or what the last minutes really brought if that is more. */
	function measurePace() {
		const clicks = minute.seconds >= 10 && !Game.hasBuff('Cursed finger') ? minute.clicks / minute.seconds : 0;
		const steady = Game.unbuffedCps * (1 - (Game.cpsSucked || 0)) + clicks * Game.computedMouseCps / clickBoost();
		return Math.max(steady, whole.seconds >= 3 * MINUTE ? whole.baked / whole.seconds : 0);
	}

	/** Seconds until this many cookies are baked. */
	const baking = cookies => cookies <= 0 ? 0 : pace > 0 ? cookies / pace : Infinity;
	const saving = cost => baking(cost - Game.cookies);

	// ---------------------------------------------------------------- Now

	function effects() {
		return buffs().filter(buff => buff.visible !== false && buff.time > 0).sort((a, b) => a.time - b.time).map(buff => {
			const [value, help, tone] = describe(buff);
			return card('now_' + buff.name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, ''), 'Now', plain(buff.dname || buff.name), value,
				{ progress: buff.time / buff.maxTime, until: buff.time / Game.fps, tone, help });
		});
	}

	function describe(buff) {
		if (EFFECTS[buff.name]) return EFFECTS[buff.name];
		if (buff.name === 'Cursed finger') return ['only clicks pay', `Production stands still. Each click pays ${num(buff.power)}.`, null];
		if (buff.multCpS !== undefined) return [`production ${times(buff.multCpS)}`, 'Multiplies all production.', buff.multCpS < 1 ? 'warn' : 'good'];
		if (buff.multClick !== undefined) return [`clicks ${times(buff.multClick)}`, 'Multiplies what each click pays.', buff.multClick < 1 ? 'warn' : 'good'];
		return ['running', 'It ends by itself.', null];
	}

	function together() {
		const strong = buffs().filter(buff => buff.multCpS !== undefined || buff.multClick !== undefined);
		if (strong.length < 2) return null;
		const baked = strong.reduce((all, buff) => all * (buff.multCpS === undefined ? 1 : buff.multCpS), 1);
		const clicks = Game.hasBuff('Cursed finger') ? baked : clickBoost();
		const both = clicks > baked * 1.05;
		return card('now_together', 'Now', 'All together', both ? brief(times(baked), ', clicks ' + times(clicks)) : 'production ' + times(baked), {
			tone: baked > 1 || clicks > 1 ? 'good' : 'warn', help: 'Everything that is running, multiplied.'
		});
	}

	function income() {
		if (minute.seconds < 59 || !(minute.baked > 0)) return null;
		const here = minute.baked / minute.seconds * 60;
		if (usual.seconds < 2 * MINUTE || !(usual.baked > 0)) {
			return card('now_income', 'Now', 'Baked this minute', num(here), { help: 'Soon this can be compared with what is usual.' });
		}
		const before = usual.baked / usual.seconds * 60, ratio = here / before;
		return card('now_income', 'Now', 'Baked this minute', times(Math.round(ratio * 10) / 10) + ' the usual', {
			tone: ratio >= 1.5 ? 'good' : ratio <= 0.5 ? 'warn' : null,
			help: `${num(here)}, against ${num(before)} in a usual minute.`
		});
	}

	function clicking() {
		if (minute.seconds < 59 || !(minute.clicks || usual.clicks)) return null;
		const each = minute.clicks / minute.seconds, before = usual.seconds < 2 * MINUTE ? '' : ` (usually ${Beautify(usual.clicks / usual.seconds * 60)})`;
		return card('now_clicks', 'Now', 'Clicks this minute', brief(Beautify(each * 60), before), {
			help: `${Beautify(each, 1)} a second, and each pays ${num(Game.computedMouseCps)} now.`
		});
	}

	function research() {
		if (!(Game.researchT > 0 && Game.nextResearch)) return null;
		return card('now_research', 'Now', 'Research', 'under way', { until: Game.researchT / Game.fps, tone: 'wait', help: 'Then something new goes on sale.' });
	}

	function pledge() {
		if (!(Game.pledgeT > 0)) return null;
		return card('now_pledge', 'Now', 'Elder pledge', 'holding',
			{ until: Game.pledgeT / Game.fps, progress: Game.pledgeT / Game.getPledgeDuration(), help: 'The elders stay calm until it runs out.' });
	}

	// ---------------------------------------------------------------- Golden cookies

	const metGolden = () => Game.goldenClicks + Game.missedGoldenClicks > 0;
	const goldenOff = () => has('Golden switch [off]');  // owning it means the switch is on
	const onlyWrath = () => Game.elderWrath >= 3 || god('scorn') > 0;

	/** Seconds until this share of golden cookies or reindeer has shown up, if none has so far.
	 *  Each frame the chance is (how far into the window)^5, and that adds up to frames * (how far)^6 / 6. */
	function showsUp(type, share, waited) {
		const range = type.maxTime - type.minTime;
		const inside = range > 0 ? Math.max(0, waited - type.minTime) / range : 0;
		const at = range > 0 ? Math.min(1, Math.pow(Math.pow(inside, 6) - 6 * Math.log(1 - share) / range, 1 / 6)) : 0;
		return Math.max(0, type.minTime + at * range - waited) / Game.fps;
	}

	function coming(kind, id, label, name) {
		const type = Game.shimmerTypes[kind];
		const seen = Game.shimmers.filter(one => one.type === kind && !one.noCount);
		if (seen.length) {
			const bad = seen.every(one => one.wrath);
			return card(id, 'Golden cookies', kind === 'golden' && bad ? 'Wrath cookie' : name, seen.length > 1 ? seen.length + ' on screen' : 'on screen', {
				until: Math.min(...seen.map(one => one.life)) / Game.fps, tone: bad ? 'warn' : 'good', pressing: true,
				help: bad ? 'It can do harm as well as good.' : 'Catch it before it is gone.'
			});
		}
		if (!type.spawnConditions()) return null;
		const closed = (type.minTime - type.time) / Game.fps;
		const after = share => span(type.minTime / Game.fps + showsUp(type, share, type.minTime));
		const help = `Never within ${span(type.minTime / Game.fps)} of the last one. Half come by ${after(0.5)}, 99 in 100 by ${after(0.99)}.`;
		if (closed > 0) return card(id, 'Golden cookies', label, 'not yet', { progress: type.time / type.minTime, until: closed, tone: 'wait', help });
		const late = showsUp(type, 0.99, type.minTime) + closed;  // by then nearly every one has come
		return card(id, 'Golden cookies', label, 'any moment', { progress: 1, until: late > 0 ? late : null, tone: 'good', help });
	}

	function nextGolden() {
		if (goldenOff()) {
			return card('golden_next', 'Golden cookies', 'Golden switch', 'on, none will come', { help: 'More production, but no golden cookies.' });
		}
		const type = Game.shimmerTypes.golden;
		if (type.chain > 0 && !type.n) {
			return card('golden_next', 'Golden cookies', 'Cookie chain', 'next one soon',
				{ until: (type.minTime - type.time) / Game.fps, tone: 'good', pressing: true, help: 'Each pays about ten times the last. Missing one ends it.' });
		}
		return metGolden() || type.n ? coming('golden', 'golden_next', onlyWrath() ? 'Next wrath cookie' : 'Next golden cookie', 'Golden cookie') : null;
	}

	let sawReindeer = false;  // the game only counts the ones that were caught

	function nextReindeer() {
		sawReindeer = sawReindeer || Game.reindeerClicked > 0 || won('Oh deer') || Game.shimmerTypes.reindeer.n > 0;
		return sawReindeer ? coming('reindeer', 'golden_reindeer', 'Next reindeer', 'Reindeer') : null;
	}

	// "Lucky!" pays 15% of the bank, but no more than 15 minutes of production.
	const luckyBank = () => 900 / 0.15 * Game.unbuffedCps;

	function luckyGain() {
		let gain = 1 + aura(onlyWrath() ? 'Unholy Dominion' : 'Ancestral Metamorphosis') * 0.1;
		if (has('Green yeast digestives')) gain *= 1.01;
		if (has('Dragon fang')) gain *= 1.03;
		return gain * Game.eff(onlyWrath() ? 'wrathCookieGain' : 'goldenCookieGain');
	}

	function bank() {
		if (!Game.goldenClicks || goldenOff() || !(Game.unbuffedCps > 0)) return null;
		const need = luckyBank(), gain = luckyGain(), most = Game.cookiesPs * 900;
		const pay = gain * Math.min(Game.cookies * 0.15, most) + 13;
		const cards = [bankFor('golden_bank', 'Bank for Lucky', need,
			`Lucky! pays 15% of the bank, up to 15 min of production: now ${num(pay)}, at most ${num(gain * most + 13)}.`)];
		if (!onlyWrath() && (Game.cookies >= need || has('Get lucky'))) {  // wrath cookies bring no Frenzy
			cards.push(bankFor('golden_bank_frenzy', 'Bank for Lucky + Frenzy', need * 7, 'In a Frenzy, Lucky! can pay seven times as much and needs seven times the bank.'));
		}
		return cards;
	}

	function bankFor(id, label, need, help) {
		const full = Game.cookies >= need;
		return card(id, 'Golden cookies', label, full ? 'full' : brief(percent(Game.cookies / need), ' of ' + num(need)),
			{ progress: Game.cookies / need, until: full ? null : saving(need), tone: full ? 'good' : null, help });
	}

	function tally() {
		if (!metGolden()) return null;
		const caught = Game.goldenClicks, missed = Game.missedGoldenClicks;
		return card('golden_tally', 'Golden cookies', 'Golden cookies caught', brief(num(caught), missed ? `, missed ${num(missed)}` : ', missed none'),
			{ help: `${percent(caught / (caught + missed))} of all that ever came. ${num(Game.goldenClicksLocal)} in this run.` });
	}

	// ---------------------------------------------------------------- Goals

	const listed = new Map();  // building -> its steps, which never change

	/** Where a building unlocks something, lowest first, read from the game's own tiers. */
	function stepsOf(me) {
		if (!listed.has(me)) {
			const steps = me.id ? [] : CURSORS.slice(), partner = one => one.buildingTie1 === me ? one.buildingTie2 : one.buildingTie1;
			if (me.id) {
				for (const one of Object.values(me.tieredUpgrades)) steps.push([Game.Tiers[one.tier].unlock, '', one.name]);
				for (const one of Object.values(me.tieredAchievs)) steps.push([Game.Tiers[one.tier].achievUnlock, one.name]);
			}
			if (me.grandma) steps.push([Game.SpecialGrandmaUnlock || 15, '', me.grandma.name]);
			// These also need enough of another building, and a heavenly upgrade.
			for (const one of me.synergies) {
				const tier = Game.Tiers[one.tier];
				steps.push([tier.unlock, '', one.name, () => has(tier.req) && partner(one).amount >= tier.unlock]);
			}
			listed.set(me, steps.sort((a, b) => a[0] - b[0]));
		}
		return listed.get(me);
	}

	/** The next number past `have` that still unlocks something. The steps come lowest first. */
	function nextStep(steps, have) {
		let next = null;
		for (const [at, achievement, upgrade, possible] of steps) {
			if (at <= have) continue;
			if (next && at > next.at) break;
			const up = !!upgrade && !!Game.Upgrades[upgrade] && !found(upgrade) && (!possible || possible());
			const win = !!achievement && !!Game.Achievements[achievement] && !won(achievement);
			if (!up && !win) continue;
			next = { at, up: up || !!next && next.up, win: win || !!next && next.win };
		}
		if (next) next.gives = next.up && next.win ? 'an upgrade and an achievement' : next.up ? 'an upgrade' : 'an achievement';
		return next;
	}

	/** About what this many more of a building cost. Quicker than the game's own sum, which is only asked for what is shown. */
	function estimate(me, count) {
		const grow = Game.priceIncrease, flat = Math.min(count, Math.max(0, me.free - me.amount));
		return me.basePrice * discount * (flat + Math.pow(grow, Math.max(0, me.amount - me.free)) * (Math.pow(grow, count - flat) - 1) / (grow - 1));
	}

	let chosen = [], picked = [];  // the goals shown last time, and those of this time

	/** The goals that take the least time. One that is already shown stays until another is clearly quicker. */
	function nearest(goals, most) {
		const rank = goal => goal.wait * (chosen.includes(goal.id) ? 0.8 : 1);
		return goals.sort((a, b) => rank(a) - rank(b) || (a.cost || 0) - (b.cost || 0)).slice(0, most);
	}

	const place = (id, number) => number ? `${id}_${number + 1}` : id;

	function buildingGoals() {
		const goals = [];
		for (const me of buildings()) {
			const next = me.amount > 0 && nextStep(stepsOf(me), me.amount);
			if (!next) continue;
			const missing = next.at - me.amount, cost = estimate(me, missing);
			goals.push({ id: me.name, me, next, missing, cost, wait: saving(cost) });
		}
		return nearest(goals, 2).filter((goal, number) => !number || goal.wait < HOUR).map(({ id, me, next, missing }, number) => {
			const cost = me.getSumPrice(missing), wait = saving(cost);
			picked.push(id);
			return card(place('goal_building', number), 'Goals', `${next.at} ${plain(me.plural)}`, brief(missing + ' more', ' for ' + num(cost)),
				{ progress: me.amount / next.at, until: wait || null, tone: wait ? null : 'good', help: `Unlocks ${next.gives}.` });
		});
	}

	/** Upgrades on sale, cheapest first, without switches, research and what the player has set aside. */
	function onSale() {
		const aside = has('Inspired checklist');
		return Game.UpgradesInStore
			.filter(one => !one.bought && !['toggle', 'tech'].includes(one.pool) && !one.priceLumps && !(aside && one.isVaulted()))
			.map(one => ({ name: plain(one.dname), cost: one.getPrice() })).sort((a, b) => a.cost - b.cost);
	}

	function upgradeGoals() {
		const cards = [];
		let left = Game.cookies, count = 0;
		while (count < wares.length && wares[count].cost <= left) left -= wares[count++].cost;
		if (count) {
			const names = wares.slice(0, Math.min(count, 3)).map(one => cut(one.name));
			if (count > 3) names.push(`${count - 3} more`);
			cards.push(card('goal_upgrades', 'Goals', 'Upgrades in reach', `${count} of ${wares.length} on sale`, { tone: 'good', help: `Cheapest first: ${list(names)}.` }));
		}
		const next = wares.find(one => one.cost > Game.cookies);
		if (next) {
			cards.push(card('goal_upgrade', 'Goals', next.name, brief(num(next.cost - Game.cookies), ' to go'),
				{ progress: Game.cookies / next.cost, until: saving(next.cost), help: `The next upgrade your bank doesn't cover. It costs ${num(next.cost)}.` }));
		}
		return cards;
	}

	function milkGoal() {
		const next = nextStep(MILK, Game.AchievementsOwned);
		if (!next || next.at - Game.AchievementsOwned > 10) return null;
		return card('goal_milk', 'Goals', 'Next milk upgrade', many(next.at - Game.AchievementsOwned, 'achievement') + ' off',
			{ progress: Game.AchievementsOwned / next.at, help: `It unlocks at ${next.at} achievements.` });
	}

	// Each of these gives one goal: { id, label, have, need, gives, wait } and what else its card should say.
	const threshold = (list, have) => list.find(one => !one.won && one.threshold > have);
	const counted = (id, steps, have, label, wait) => {
		const next = nextStep(steps, have);
		return next && {
			id, label: label(num(next.at)), have, need: next.at, gives: next.gives, wait: wait(next.at - have, next.at),
			until: wait === unhurried ? null : undefined
		};
	};
	const onAverage = goal => goal && Object.assign(goal, { note: ' The time is an average.' });
	/** For what only the player can hurry. It ranks the goal by how far along it is, and no time is shown. */
	const unhurried = (missing, need) => 5 * HOUR * missing / need;

	function baked() {
		const have = Game.cookiesEarned, next = threshold(Game.BankAchievements, have);
		return next && { id: 'baked', label: `Bake ${num(next.threshold)}`, have, need: next.threshold, wait: baking(next.threshold - have) };
	}

	function perSecond() {
		const have = Game.cookiesPsRaw, next = threshold(Game.CpsAchievements, have);
		if (!next || have < next.threshold / 2) return null;
		// What it takes at the best price per cookie a second that is on offer now.
		const price = Math.min(...buildings().filter(me => me.storedTotalCps > 0).map(me => me.getPrice() / me.storedCps)) * Game.buildingCps / have;
		return {
			id: 'per_second', label: `${num(next.threshold)} per second`, have, need: next.threshold, wait: saving((next.threshold - have) * price),
			value: `at ${num(have)}`, until: null, note: ' Golden cookie effects don\'t count.'
		};
	}

	const clickedOut = missing => missing / (minute.seconds >= 10 ? minute.byHand / minute.seconds : 0);
	const cheapestOf = shops => missing => missing > 100 ? Infinity
		: saving(Math.min(...shops().filter(me => me.amount > 0).map(me => estimate(me, missing))));
	const cursorsAndGrandmas = () => [Game.Objects.Cursor, Game.Objects.Grandma];
	const firstWares = missing => missing > wares.length ? Infinity : saving(wares.slice(0, missing).reduce((all, one) => all + one.cost, 0));
	const ripened = missing => (Game.lumpT + Game.lumpRipeAge * missing - now) / 1000;

	const ACHIEVEMENTS = [
		baked, perSecond, fromOneBuilding, ofEveryBuilding,
		() => counted('by_hand', CLICKED, Game.handmadeCookies, at => `${at} by clicking`, clickedOut),
		() => metGolden() && !goldenOff()
			&& onAverage(counted('golden', GOLDEN, Game.goldenClicks, at => `${at} golden cookies`, missing => eachTime(Game.shimmerTypes.golden, missing))),
		() => Game.season === 'christmas' && Game.reindeerClicked > 0
			&& onAverage(counted('reindeer', REINDEER, Game.reindeerClicked, at => `${at} reindeer caught`, missing => eachTime(Game.shimmerTypes.reindeer, missing))),
		() => Game.wrinklersPopped > 0 && counted('wrinklers', WRINKLERS, Game.wrinklersPopped, at => `${at} wrinklers popped`, unhurried),
		() => counted('own_buildings', BUILDINGS, Game.BuildingsOwned, at => `${at} buildings`, cheapestOf(buildings)),
		() => counted('hands', HANDS, Game.Objects.Cursor.amount + Game.Objects.Grandma.amount, at => `${at} cursors and grandmas`, cheapestOf(cursorsAndGrandmas)),
		() => counted('own_upgrades', UPGRADES, Game.UpgradesOwned, at => `${at} upgrades`, firstWares),
		() => counted('grandmas', GRANDMAS, Game.GrandmaSynergies.filter(has).length, at => `${at} kinds of grandma`, unhurried),
		() => counted('kittens', KITTENS, Game.UpgradesByPool.kitten.filter(one => has(one.name)).length, at => `${at} kitten upgrades`, unhurried),
		() => lumpsGrow() && counted('lumps', LUMPS, Game.lumpsTotal, at => `${at} sugar lumps`, ripened),
		() => counted('spells', SPELLS, minigame('Wizard tower').spellsCastTotal, at => `${at} spells cast`, unhurried),
		() => counted('harvests', HARVESTS, minigame('Farm').harvestsTotal, at => `${at} plants harvested`, unhurried)
	];

	/** How long golden cookies or reindeer usually take, by the game's own rule. A running cookie chain is left out. */
	function usualWait(type) {
		const calm = Object.create(type, { chain: { value: 0 } });
		return showsUp({ minTime: calm.getMinTime({ wrath: 0 }), maxTime: calm.getMaxTime({ wrath: 0 }) }, 0.5, 0);
	}

	/** Seconds until this many more have come. */
	const eachTime = (type, missing) => (type.chain > 0 ? usualWait(type) : showsUp(type, 0.5, type.time)) + (missing - 1) * usualWait(type);

	function fromOneBuilding() {
		let best = null;
		for (const me of buildings()) {
			const rate = me.storedTotalCps * Game.globalCpsMult;
			for (const { pow, achiev } of rate > 0 ? me.productionAchievs : []) {
				const wait = (pow - me.totalCookies) / rate;
				if (achiev.won || wait <= 0 || (best && best.wait <= wait)) continue;
				best = { id: 'one_building', label: `${num(pow)} from ${plain(me.plural)}`, have: me.totalCookies, need: pow, wait };
			}
		}
		return best;
	}

	function ofEveryBuilding() {
		const all = buildings(), least = Math.min(...all.map(me => me.amount)), next = nextStep(OF_EVERYTHING, least);
		const short = next ? all.filter(me => me.amount < next.at) : [];
		if (!next || (next.at === 1 && short.length > 2)) return null;
		return {
			id: 'every_building', label: `${next.at} of every building`, have: all.length - short.length, need: all.length, gives: next.gives,
			value: many(short.length, 'kind') + ' short', wait: saving(short.reduce((cost, me) => cost + estimate(me, next.at - me.amount), 0))
		};
	}

	function achievementGoals() {
		const goals = ACHIEVEMENTS.map(attempt).filter(goal => goal && goal.wait < 3 * HOUR);
		return nearest(goals, 3).map((goal, number) => {
			picked.push(goal.id);
			return card(place('goal_next', number), 'Goals', goal.label, goal.value || brief(num(goal.need - goal.have), ' to go'), {
				progress: goal.have / goal.need, until: goal.until === undefined ? goal.wait || null : goal.until,
				help: `Unlocks ${goal.gives || 'an achievement'}.` + (goal.note || '')
			});
		});
	}

	// ---------------------------------------------------------------- Ascension

	const lifetime = () => Game.cookiesReset + Game.cookiesEarned;
	const levels = cookies => Math.floor(Game.HowMuchPrestige(cookies));

	function ascending() {
		if (lifetime() < 1e11 && !Game.prestige) return null;
		const have = levels(Game.cookiesReset), gain = levels(lifetime()) - have;
		const sensible = Math.max(365, have);
		return card('ascend_gain', 'Ascension', 'Ascending now adds', gain > 0 ? many(gain, 'level') : 'nothing yet', {
			progress: gain / sensible, tone: gain >= sensible ? 'good' : null,
			help: (gain > 0 ? `You have ${num(have)}, and would get ${num(Game.heavenlyChips + gain)} chips to spend. ` : 'It takes a trillion cookies. ')
				+ (have >= 365 ? 'The bar is full when it doubles your prestige.' : 'The bar is full at 365, a popular first goal.')
		});
	}

	/** The next level, or the next round number of levels when they fly by. */
	function nextLevel() {
		if (lifetime() < 1e11 && !Game.prestige) return null;
		const level = levels(lifetime()), cookies = Game.HowManyCookiesReset, few = Math.max(1, level / 1000);
		const each = baking(cookies(level + few) - cookies(level)) / few;  // seconds a level takes, on average over the next few
		const step = each >= MINUTE ? 1 : Math.pow(10, Math.ceil(Math.log10(MINUTE / each)));
		const target = (Math.floor(level / step) + 1) * step, start = cookies(target - step), left = cookies(target) - lifetime();
		const more = levels(lifetime() + pace * HOUR) - level;
		return card('ascend_next', 'Ascension', 'Prestige ' + (target < 1e12 ? SimpleBeautify(target) : num(target)), brief(num(left), ' to go'), {
			progress: (lifetime() - start) / (cookies(target) - start), until: baking(left), tone: 'wait',
			help: 'The level you would have after ascending.' + (more > 0 ? ` The next hour adds about ${num(more)}.` : '')
		});
	}

	/** What a wrinkler pays when it is popped now. */
	function pays(wrinkler) {
		let share = 1.1 * (1 + aura('Dragon Guts') * 0.2);
		if (has('Sacrilegious corruption')) share *= 1.05;
		if (has('Wrinklerspawn')) share *= 1.05;
		if (wrinkler.type === 1) share *= 3;
		return wrinkler.sucked * share * [1, 1.15, 1.1, 1.05][god('scorn')];
	}

	function wrinklers() {
		const here = Game.wrinklers.filter(one => one.phase > 0);
		if (!here.length) return null;
		const most = Game.getWrinklersMax(), held = here.reduce((all, one) => all + pays(one), 0);
		return card('ascend_wrinklers', 'Ascension', 'Wrinklers hold', held < 1 ? 'nothing yet' : brief(num(held), ` in ${here.length}`), {
			progress: here.length / most,
			help: `${here.length} of ${most}. They eat ${percent(Game.cpsSucked)} of production and pay back more when popped. Ascending loses it.`
		});
	}

	function chips() {
		return card('ascend_chips', 'Ascension', 'Heavenly chips', num(Game.heavenlyChips) + ' to spend', { help: 'You keep what you don\'t spend.' });
	}

	function heavenly() {
		const open = Game.PrestigeUpgrades.filter(one => one.canBePurchased && !one.bought)
			.map(one => ({ name: plain(one.dname), cost: one.getPrice() })).sort((a, b) => a.cost - b.cost);
		if (!open.length) return null;
		const near = open.filter(one => one.cost <= Game.heavenlyChips), dearest = near[near.length - 1], next = open[near.length];
		return card('ascend_reach', 'Ascension', 'Upgrades in reach', `${near.length} of ${open.length} open`, {
			tone: near.length ? 'good' : null,
			help: (dearest ? `The dearest is ${cut(dearest.name)} for ${num(dearest.cost)}.` : 'None yet.')
				+ (next ? ` ${cut(next.name)} needs ${num(next.cost - Game.heavenlyChips)} more.` : '')
		});
	}

	// ---------------------------------------------------------------- Collections

	/** The day of the year Easter falls on, counted like the game does. */
	function easter(year) {
		const C = Math.floor(year / 100), N = year % 19, K = Math.floor((C - 17) / 25);
		let I = (C - Math.floor(C / 4) - Math.floor((C - K) / 3) + 19 * N + 15) % 30;
		I -= Math.floor(I / 28) * (1 - Math.floor(I / 28) * Math.floor(29 / (I + 1)) * Math.floor((21 - N) / 11));
		const L = I - (year + Math.floor(year / 4) + I + 2 - C + Math.floor(C / 4)) % 7, M = 3 + Math.floor((L + 40) / 44);
		return Math.floor((new Date(year, M - 1, L + 28 - 31 * Math.floor(M / 4)) - new Date(year, 0, 0)) / (DAY * 1000));
	}

	/** The season that belongs to a day of the year. The first one that fits counts, like in the game. */
	function calendar(day, leap, bunny) {
		if (day >= 41 && day <= 46) return 'valentines';
		if (day >= 90 - leap && day <= 92 + leap) return 'fools';
		if (day >= 297 + leap && day <= 304 + leap) return 'halloween';
		if (day >= 349 + leap && day <= 365 + leap) return 'christmas';
		return day >= bunny - 7 && day <= bunny ? 'easter' : '';
	}

	/** When the calendar ends this season, or null if it is over. The game only looks at the calendar when it starts. */
	function seasonEnds(season) {
		const year = new Date(now).getFullYear(), start = new Date(year, 0, 0).getTime();
		const leap = new Date(year, 1, 29).getMonth() === 1 ? 1 : 0, bunny = easter(year);
		let day = Math.floor((now - start) / (DAY * 1000));
		if (calendar(day, leap, bunny) !== season) return null;
		while (calendar(day, leap, bunny) === season) day++;
		return start + day * DAY * 1000;
	}

	function season() {
		if (!Game.season || !Game.seasons[Game.season]) return null;
		const missing = SEASON_DROPS.some(([, , names, when]) => when === Game.season && Game[names].some(drop => !found(drop)));
		const make = (value, left, soon, help) => card('season', 'Collections', plain(Game.seasons[Game.season].name), value,
			{ until: left, tone: missing && left !== null && left < soon ? 'warn' : null, pressing: missing && left !== null && left < soon, help });
		if (has('Eternal seasons')) return make('stays for good', null, 0, 'Seasons don\'t end any more.');
		if (Game.season !== Game.baseSeason) return make('switched on by you', Game.seasonT / Game.fps, HOUR, 'It ends when the time is up.');
		const end = seasonEnds(Game.season), day = new Date(end - 1000);
		if (end === null) return make('until you restart', null, 0, 'By the calendar it is already over.');
		return make(`until ${day.getDate()} ${MONTHS[day.getMonth()]}`, (end - now) / 1000, 2 * DAY, 'A game that stays open keeps the season until it is restarted.');
	}

	function santa() {
		if (!has('A festive hat') || Game.santaLevel >= 14) return null;
		const cost = Math.pow(Game.santaLevel + 1, Game.santaLevel + 1), ready = Game.cookies > cost;
		return card('santa', 'Collections', 'Santa', brief(`form ${Game.santaLevel + 1} of 15`, ready ? ', can evolve' : ''), {
			progress: Game.santaLevel / 14, until: ready ? null : saving(cost), tone: ready ? 'good' : null,
			help: `The next form costs ${num(cost)} and brings a gift.`
		});
	}

	function collection(id, label, names, help) {
		const got = names.filter(found), waiting = got.filter(name => !has(name)).length;
		if (got.length === names.length && !waiting) return null;
		return card(id, 'Collections', label, `${got.length} of ${names.length}`,
			{ progress: got.length / names.length, help: (waiting ? `${waiting} still for sale in the store. ` : '') + help });
	}

	function seasonDrops() {
		return SEASON_DROPS.map(([id, label, names, when, known, help]) =>
			Game[names].some(found) || (Game.season === when && known()) ? collection(id, label, Game[names], help) : null);
	}

	function dragon() {
		if (!has('A crumbly egg')) return null;
		const last = Game.dragonLevels.length - 1, level = Game.dragonLevels[Game.dragonLevel];
		const cards = [];
		if (Game.dragonLevel < last) {
			const ready = level.cost(), cost = plain(level.costStr());
			cards.push(card('dragon', 'Collections', 'Dragon', brief(`step ${Game.dragonLevel} of ${last}`, ready ? ', can train' : ''),
				{ progress: Game.dragonLevel / last, tone: ready && Game.dragonLevel < 5 ? 'good' : null, help: `The next step takes ${cost}.` }));
		}
		if (has('Pet the dragon') && Game.dragonLevel >= 8) {
			cards.push(collection('dragon_drops', 'Dragon drops', DRAGON_DROPS, 'Petting the dragon finds them. Every quarter of an hour has its own.'));
		}
		return cards;
	}

	function goldenSwitch() {
		if (!has('Golden switch') || !has('Residual luck')) return null;
		const all = Game.goldenCookieUpgrades, own = all.filter(has).length;
		return card('golden_upgrades', 'Collections', 'Golden switch bonus', `+${50 + own * 10}%, ${own} of ${all.length}`,
			{ progress: own / all.length, help: '50%, and 10% more for each golden cookie upgrade you own.' });
	}

	function fortunes() {
		if (!has('Fortune cookies')) return null;
		return collection('fortunes', 'Fortunes', Game.Tiers.fortune.upgrades.map(one => one.name), 'They pass by in the news now and then.');
	}

	let totals = { of: '' };

	/** How many achievements and upgrades there are. That only changes when a mod adds some. */
	function countAll() {
		const of = Game.AchievementsN + '/' + Game.UpgradesN;
		if (totals.of === of) return totals;
		return totals = {
			of, achievements: Object.values(Game.Achievements).filter(one => Game.CountsAsAchievementOwned(one.pool)).length,
			upgrades: Object.values(Game.Upgrades).filter(one => Game.CountsAsUpgradeOwned(one.pool)).length,
			heavenly: Object.values(Game.Upgrades).filter(one => one.pool === 'prestige').length
		};
	}

	function statistics() {
		const all = countAll();
		const heavenly = Game.PrestigeUpgrades.filter(one => one.bought && one.pool === 'prestige').length;
		const make = (id, label, own, most, help) => own < most
			? card(id, 'Collections', label, `${num(own)} of ${num(most)}`, { progress: own / most, help }) : null;
		return [
			make('achievements', 'Achievements', Game.AchievementsOwned, all.achievements, 'Each adds 4% milk. Shadow achievements don\'t count.'),
			make('upgrades', 'Upgrades', Game.UpgradesOwned, all.upgrades, 'In this run.'),
			Game.prestige > 0 ? make('heavenly_upgrades', 'Heavenly upgrades', heavenly, all.heavenly, 'You keep them for good.') : null
		];
	}

	// ---------------------------------------------------------------- Sugar lump

	function lump() {
		if (!lumpsGrow()) return null;
		const age = now - Game.lumpT, { lumpMatureAge: mature, lumpRipeAge: ripe, lumpOverripeAge: falls } = Game;
		const make = (value, end, tone, help) => card('lump', 'Sugar lump', 'Growing lump', value,
			{ progress: age / ripe, until: (end - age) / 1000, tone, pressing: tone === 'good', help });
		if (age < mature) return make('not mature', mature, 'wait', `Ripe in ${span((ripe - age) / 1000)}. It also grows while the game is closed.`);
		if (age < ripe) return make('mature, not ripe', ripe, 'wait', 'Harvesting it now fails half the time. Once ripe it never does.');
		return make('ripe', falls, 'good', 'Click it to harvest it. After that it falls and harvests itself.');
	}

	function lumpType() {
		// The game shows the type in its tooltip from three sevenths of the time on.
		if (!lumpsGrow() || (now - Game.lumpT) / Game.lumpOverripeAge * 7 < 3) return null;
		const [name, help] = LUMP_TYPES[Game.lumpCurrentType] || ['ordinary', 'Gives one lump.'];
		return card('lump_type', 'Sugar lump', 'Kind of lump', name, { help });
	}

	function lumps() {
		if (!lumpsGrow() || !(Game.lumps > 0 || Game.lumpRefill > 0)) return null;
		const level = Math.min(...buildings().filter(me => me.amount > 0).map(me => me.level)), sweet = has('Sugar baking');
		const cards = [card('lumps', 'Sugar lump', 'Lumps in hand', num(Game.lumps), {
			progress: sweet ? Game.lumps / 100 : null,
			help: sweet ? 'Each unspent lump gives +1% production, up to 100 of them.'
				: isFinite(level) ? `The cheapest building level costs ${many(level + 1, 'lump')}.` : 'They are spent on building levels.'
		})];
		if (Game.lumpRefill > 0) {
			cards.push(card('lump_refill', 'Sugar lump', 'Next minigame refill', 'not yet',
				{ until: Game.lumpRefill / Game.fps, tone: 'wait', help: 'A lump can refill a minigame every 15 minutes.' }));
		}
		return cards;
	}

	// ---------------------------------------------------------------- Garden

	const nextTick = M => Math.max(0, Math.min(M.nextStep - now, M.stepT * 1000)) / 1000;

	/** Every plant with the average time until it matures or withers, worked out like in the game's own tooltip. */
	function plants(M) {
		const quick = 1 + 0.05 * aura('Supreme Intellect'), first = nextTick(M), all = [];
		M.plot.forEach((row, y) => row.forEach(([id, age], x) => {
			if (!id || !M.isTileUnlocked(x, y)) return;
			const kind = M.plantsById[id - 1], boost = M.plotBoost[y][x][0] * quick;
			const step = (kind.ageTick + kind.ageTickR / 2) * boost;
			const until = end => first + (Math.max(1, Math.ceil((end - age) / step)) - 1) * M.stepT;
			const mature = age >= kind.mature;
			all.push({
				name: plain(kind.name), kind, mature, until: until(mature ? 100 : kind.mature), mortal: !kind.immortal,
				last: !kind.immortal && age + Math.ceil((kind.ageTick + kind.ageTickR) * boost) >= 100  // the next tick may be too much
			});
		}));
		return all.sort((a, b) => a.until - b.until);
	}

	const bed = (id, label, value, more) => card('garden_' + id, 'Garden', label, value, more);

	function garden() {
		const M = minigame('Farm');
		if (!M) return null;
		if (M.freeze) return bed('tick', 'Garden', 'frozen', { help: 'Nothing grows, withers or helps until you unfreeze it.' });
		if (!planted.length) return bed('tick', 'Garden', 'nothing planted', { help: 'Plants help while they stand.' });
		const grown = planted.filter(one => one.mature).length;
		return bed('tick', 'Next garden tick', every(M.stepT),
			{ until: nextTick(M), tone: 'wait', help: `${grown} of ${many(planted.length, 'plant')} ${grown === 1 ? 'is' : 'are'} mature.` });
	}

	function harvest() {
		const M = minigame('Farm'), ready = planted.filter(one => one.mature && !one.kind.unlocked);
		if (!ready.length) return null;
		return bed('seed', 'New seed to harvest', brief(ready[0].name, ready.some(one => one.name !== ready[0].name) ? ' and more' : ''),
			{ tone: 'good', pressing: !M.freeze && ready.some(one => one.last), help: 'Harvesting it now unlocks its seed.' });
	}

	function growing() {
		if (!planted.length || minigame('Farm').freeze) return null;
		const young = planted.find(one => !one.mature), old = planted.find(one => one.mature && one.mortal);
		const uneven = 'On average. Plants don\'t age evenly.';
		return [
			young && bed('mature', 'Next to mature', young.name, { until: young.until, tone: 'wait', help: uneven }),
			old && bed('wither', 'Next to wither', old.name,
				{ until: old.until, tone: old.last ? 'warn' : null, help: old.last ? 'It may be gone after the next tick.' : uneven })
		];
	}

	function seeds() {
		const M = minigame('Farm');
		return M && M.plantsUnlockedN < M.plantsN ? bed('seeds', 'Seeds found', `${M.plantsUnlockedN} of ${M.plantsN}`,
			{ progress: M.plantsUnlockedN / M.plantsN, help: 'New plants sprout next to mature ones.' }) : null;
	}

	// ---------------------------------------------------------------- Stock market

	const money = n => (n < 0 ? '-$' : '$') + num(Math.abs(n));
	const change = n => (n < 0 ? '-' : '+') + Math.abs(Math.round(n * 100)) + '%';

	const goodName = good => plain(good.name.replace('%1', Game.bakeryName));
	const share = (id, label, value, more) => card('market_' + id, 'Stock market', label, value, more);

	/** What the stocks in hand are worth, against the last price paid for each and against everything spent. */
	function stocks() {
		const M = minigame('Bank'), all = M ? M.goodsById.filter(good => good.stock > 0) : [];
		if (!all.length) return null;
		const fee = 1 + 0.2 * Math.pow(0.95, M.brokers), value = goods => goods.reduce((sum, good) => sum + good.stock * good.val, 0);
		const known = all.filter(good => good.prev > 0).map(good => ({ good, gain: good.val / (good.prev * fee) - 1 })).sort((a, b) => b.gain - a.gain);
		const worth = value(all), paid = known.reduce((sum, { good }) => sum + good.stock * good.prev * fee, 0);
		const gain = paid > 0 ? value(known.map(one => one.good)) / paid - 1 : null, total = M.profit + worth;
		const cards = [share('held', 'Stocks held', brief(money(worth), gain === null ? '' : ` (${change(gain)})`), {
			tone: gain === null ? null : gain > 0 ? 'good' : 'warn',
			help: `They sell for ${num(worth * Game.cookiesPsRawHighest)} cookies.` + (gain === null ? '' : ' Compared with your last buying prices and today\'s fee.')
		})];
		if (known.length > 1) {
			const { good, gain: most } = known[0];
			cards.push(share('best', goodName(good), `${change(most)} since bought`,
				{ tone: most > 0 ? 'good' : null, help: `Your best stock. It is at ${money(good.val)}, and you last paid ${money(good.prev)} plus the fee.` }));
		}
		cards.push(share('result', 'If you sold it all', brief(money(total), ' in this run'),
			{ tone: total > 0 ? 'good' : 'warn', help: 'All you earned and spent on stocks, fees included.' }));
		return cards;
	}

	/** The stock that is furthest below the level its price drifts to, if there is room for more of it. */
	function bargain() {
		const M = minigame('Bank');
		if (!M) return null;
		const low = good => good.val / M.getRestingVal(good.id);
		const cheap = M.goodsById.filter(good => good.active && low(good) < 0.5 && good.stock < M.getGoodMaxStock(good)).sort((a, b) => low(a) - low(b))[0];
		return cheap ? share('cheap', 'Cheap stock', `${goodName(cheap)} at ${money(cheap.val)}`,
			{ help: `Prices drift towards a level of their own. This one's is ${money(M.getRestingVal(cheap.id))}.` }) : null;
	}

	function marketTick() {
		const M = minigame('Bank');
		return M ? share('tick', 'Next market tick', every(M.secondsPerTick),
			{ until: M.secondsPerTick - M.tickT / Game.fps, tone: 'wait', help: 'All prices change at once.' }) : null;
	}

	// ---------------------------------------------------------------- Grimoire and Pantheon

	/** Seconds until there is this much magic. It comes back faster the more there is. */
	function magicWait(M, goal) {
		return Math.max(0, 1000 * Math.sqrt(Math.max(M.magicM, 100)) * (Math.sqrt(goal) - Math.sqrt(M.magic))) / Game.fps;
	}

	function magic() {
		const M = minigame('Wizard tower');
		if (!M) return null;
		const full = M.magic >= M.magicM, most = Math.floor(M.magicM);
		return card('magic', 'Grimoire', 'Magic', full ? `${most}, full` : `${Math.floor(M.magic)} of ${most}`, {
			progress: M.magic / M.magicM, until: full ? null : magicWait(M, M.magicM), tone: full ? 'good' : 'wait', help: 'It comes back faster the fuller it is.'
		});
	}

	function handOfFate() {
		const M = minigame('Wizard tower');
		if (!M) return null;
		const spell = M.spells['hand of fate'], cost = M.getSpellCost(spell), ready = M.magic >= cost;
		return card('magic_hand', 'Grimoire', plain(spell.name), ready ? 'ready' : `needs ${cost}`, {
			progress: M.magic / cost, until: ready ? null : magicWait(M, cost), tone: ready ? 'good' : 'wait',
			help: `Calls a golden cookie for ${cost} magic. Right now it backfires ${Math.ceil(M.getFailChance(spell) * 100)}% of the time.`
		});
	}

	function swaps() {
		const M = minigame('Temple');
		if (!M) return null;
		const wait = HOUR * ({ 0: 16, 1: 4 }[M.swaps] || 1), all = M.swaps >= 3;
		return card('swaps', 'Pantheon', 'Worship swaps', `${M.swaps} of 3`, {
			progress: M.swaps / 3, until: all ? null : wait - (now - M.swapT) / 1000, tone: all ? null : 'wait',
			help: 'One comes back after 1 hour, or 4 with one left and 16 with none.'
		});
	}

	function slots() {
		const M = minigame('Temple'), empty = M ? M.slot.filter(id => id === -1).length : 0;
		return empty ? card('slots', 'Pantheon', 'Spirit slots', empty + ' empty', { help: 'Spirits only help from a slot.' }) : null;
	}

	/** The spirit of ages turns good and bad by the clock. */
	function ages() {
		const M = minigame('Temple'), level = M ? god('ages') : 0;
		if (!level) return null;
		const turn = [0, 3, 12, 24][level] * HOUR, effect = 0.15 * Math.sin(now / 1000 / turn * Math.PI * 2);
		return card('ages', 'Pantheon', plain(M.gods.ages.name).split(',')[0], `${change(effect)} production`, {
			until: turn / 2 - now / 1000 % (turn / 2), tone: effect < 0 ? 'warn' : 'good',
			help: `Swings between +15% and -15%. Next it turns ${effect < 0 ? 'good' : 'bad'}.`
		});
	}

	function asleep() {
		return card('now_asleep', 'Now', 'Sleep mode', 'the game is paused', { tone: 'warn', help: 'Press "Click here" in the game to wake it up.' });
	}

	// ---------------------------------------------------------------- Putting it together

	const PLAYING = [
		effects, together, income, clicking, research, pledge,
		nextGolden, nextReindeer, bank, tally,
		upgradeGoals, buildingGoals, achievementGoals, milkGoal,
		ascending, nextLevel, wrinklers,
		season, santa, seasonDrops, dragon, goldenSwitch, fortunes, statistics,
		lump, lumpType, lumps, garden, harvest, growing, seeds, stocks, bargain, marketTick, magic, handOfFate, swaps, slots, ages
	];
	const ABOVE = [chips, heavenly];  // on the ascension screen

	/** Run one part. Another version of the game may lack something, and that only costs the card. */
	function attempt(part) {
		try { return part(); } catch (problem) { return null; }
	}

	const clamp = (n, most) => Number.isFinite(n) ? Math.min(most, Math.max(0, n)) : null;

	/** Check a card. Numbers that make no sense are left out, and so is a card without a proper value. */
	function finish(one) {
		if (!one || !one.label || !one.value || /\b(NaN|undefined|null|Infinity)\b/.test(one.label + ' ' + one.value + ' ' + one.help)) return null;
		one.progress = one.progress === null ? null : clamp(one.progress, 1);
		one.until = one.until === null || one.until > 100 * DAY ? null : clamp(Math.ceil(one.until), Infinity);
		return one;
	}

	/** Groups stay together. One that needs the player soon moves up, right behind the golden cookies. */
	function inOrder(cards) {
		const rank = group => group === 'Now' ? 0 : group === 'Golden cookies' ? 1 : cards.some(one => one.group === group && one.pressing) ? 2 : 3;
		const groups = [...new Set(cards.map(one => one.group))].sort((a, b) => rank(a) - rank(b));
		const within = group => cards.filter(one => one.group === group).sort((a, b) => !!b.pressing - !!a.pressing);
		const sorted = groups.flatMap(within);
		for (const one of sorted) delete one.pressing;
		return sorted;
	}

	/** What several parts need. */
	function prepare() {
		now = Date.now();
		attempt(remember);
		pace = attempt(measurePace) || 0;
		discount = attempt(() => Game.modifyBuildingPrice({}, 1)) || 1;
		wares = attempt(onSale) || [];
		planted = attempt(() => plants(minigame('Farm'))) || [];
	}

	function read() {
		if (typeof Game === 'undefined' || !Game.ready || !Game.Objects) return [];
		prepare();
		const parts = Game.timedout ? [asleep] : Game.OnAscend || Game.AscendTimer > 0 ? ABOVE : PLAYING;
		const cards = inOrder(parts.flatMap(part => attempt(part)).map(finish).filter(Boolean));
		chosen = picked;
		picked = [];
		return cards;
	}

	read();  // the first one makes lists and is slower, so it is out of the way now
	return { read };
}
