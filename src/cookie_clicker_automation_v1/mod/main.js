// Connects the game to the bot on this computer, so it can play without seeing the window.
// This file only does what a player could do: click, catch cookies and fortunes, harvest ripe sugar lumps,
// and buy with cookies in the bank. It has deliberately no way to run other code.
// It is also the host of the suite's parts, which are joined in front of it. The blatant ones can cheat, but they
// only run while the player has switched them on, and on a copy of the save unless the player wants it for real.
// The Steam game runs on Chromium 87, so newer functions such as Object.hasOwn don't exist here.
(function () {
	const PORT = __PORT__, KEY = '__KEY__', ID = 'cookie clicker automation v1';
	const NORMAL_POOLS = ['', 'cookie'];  // not research, switches, debug or heavenly upgrades

	// ---- Talking to the bot

	const unsent = [];  // notes for the player from while nobody was listening
	let socket = null, notes = 0;
	let trusted = false;  // whether the other side has shown that it is our bot

	function reply(message) {
		if (trusted && socket.readyState === 1) socket.send(JSON.stringify(message));
		else if (message.type === 'note' && unsent.length < 10) unsent.push(message);
	}

	// One line for the player's event log. The parts use this too.
	function tell(news) {
		if (!news || news.type !== 'note' || !news.text) return;
		notes++;
		reply({ type: 'note', kind: String(news.kind || 'info').slice(0, 30), text: String(news.text).slice(0, 200) });
	}

	const say = text => tell({ type: 'note', kind: 'info', text: text });

	// ---- Playing like a player

	const SILENCE = 3000;  // milliseconds without a word from the bot before the clicking stops
	let heardAt = 0;  // the latest message
	let wanted = { kinds: [], late: 0, at: 0 };  // the latest order to catch cookies
	let pace = 0, owed = 0, countedAt = 0;  // clicks a second, and how many are due as of when
	let made = 0;  // clicks since the bot connected

	// Hidden windows get slow timers. This runs the frames that are due by the real time and no more.
	// It shares the clock and the five second limit with the game's own loop, so no time counts twice.
	function keepUp(catching) {
		const now = Date.now(), frame = 1000 / Game.fps;
		if (Game.timedout || now - Game.time < 1500) return;
		const due = Math.min(5000, now - Game.time + Game.accumulatedDelay);
		const frames = Math.max(0, Math.floor(due / frame));
		Game.time = now;
		Game.accumulatedDelay = due - frames * frame;
		Game.catchupLogic = 1;
		for (let i = 0; i < frames; i++) {
			Game.Logic();
			// A reindeer stays for four seconds, so it could come and go within one long catch-up.
			if (catching && Game.shimmers.length && !ascending()) pop(wanted.kinds, wanted.late);
		}
		Game.catchupLogic = 0;
	}

	const ascending = () => !!(Game.OnAscend || Game.AscendTimer > 0);

	// Two choices of the player that clicks would undo. A click on the big cookie, a golden cookie or a reindeer can
	// break the Shimmering veil, and a new one costs a day of cookies. A golden cookie drives the spirit Holobore out
	// of the pantheon and uses up every swap.
	const veiled = () => !!(Game.Has('Shimmering veil') && (Game.Has('Shimmering veil [off]') || !Game.Has('Shimmering veil [on]')));
	const holobore = () => !!(Game.hasGod && Game.hasGod('asceticism'));
	const explained = {};

	// Whether to hold back. Says why once, each time it comes up.
	function holdBack(why, on) {
		if (on && !explained[why]) say(why);
		return explained[why] = on;
	}

	const forTheVeil = () => holdBack('Not clicking while your Shimmering veil is on.', veiled());

	// The game forgets the player's latest mouse click when a cookie is clicked. This puts it back.
	function besidesPlayer(act) {
		const click = Game.Click;
		act();
		Game.Click = click;
	}

	function click() {
		const before = Game.cookieClicks;
		besidesPlayer(() => Game.ClickCookie(0));
		if (Game.cookieClicks > before) made++;
	}

	function setPace(rate) {
		makeClicks(Date.now());  // what is owed from before still counts at the old pace
		pace = Number.isFinite(rate) ? Math.min(45, Math.max(0, rate)) : 0;
		if (!pace) owed = 0;
	}

	// Make the clicks that are due by the real time. A window that stalls, or gets its messages in a bunch, makes up
	// for them afterwards. Nothing adds up while there is no cookie to click, or while the bot says nothing.
	function makeClicks(now) {
		const able = pace && now - heardAt < SILENCE && Game.T >= 3 && !ascending() && !Game.timedout && !forTheVeil();
		const most = Math.max(1, 2 * pace);  // two seconds' worth
		owed = able ? Math.min(most, owed + Math.max(0, now - countedAt) / 1000 * pace) : 0;
		countedAt = now;
		if (owed < 1) return;
		const theirs = Game.lastClick;
		for (; owed >= 1; owed--) {
			// The game ignores clicks less than 20 ms apart, so it is told how far apart these should have been.
			Game.lastClick = Date.now() - 1000 / pace;
			click();
		}
		Game.lastClick = theirs;  // the player's own clicks are only measured against each other
	}

	let usedAt = null, pressed = false, spot = '';  // the player's latest move, whether a button is down, and where

	// Only what the player really does. Events made by scripts aren't trusted, and a browser may repeat the last mouse
	// move when something slides along underneath a mouse that lies still.
	function noticePlayer(event) {
		if (!event.isTrusted) return;
		const mouse = event.buttons !== undefined, at = event.screenX + ' ' + event.screenY;
		if (mouse) pressed = event.buttons > 0;
		if (event.type === 'mousemove' && at === spot) return;
		if (mouse) spot = at;
		usedAt = performance.now();
	}

	// Every running effect multiplied together, for production and for clicking. A cursed finger stops production
	// but makes up for it with every click, so it isn't counted as nothing.
	function boost() {
		let all = 1;
		for (const name in Game.buffs) {
			for (const times of [Game.buffs[name].multCpS, Game.buffs[name].multClick]) if (times > 0) all *= times;
		}
		return all;
	}

	const kindOf = s => s.type === 'reindeer' ? 'reindeer' : s.type === 'golden' ? (s.wrath ? 'wrath cookie' : 'golden cookie') : '';

	// The cookies on the screen right now.
	function onScreen() {
		const count = { 'golden cookie': 0, 'wrath cookie': 0, 'reindeer': 0 };
		for (const s of Game.shimmers) if (kindOf(s)) count[kindOf(s)]++;
		return count;
	}

	function state(withSave) {
		const box = l('bigCookie').getBoundingClientRect();
		const news = {
			type: 'state', bank: Game.cookies, baked: Game.cookiesEarned, cps: Game.cookiesPs, clicks: Game.cookieClicks,
			made: made, golden: Game.goldenClicks, hidden: document.hidden || stalled, ascending: ascending(), asleep: !!Game.timedout, veil: veiled(),
			blatant: !!mode, asked: asked, boost: boost(), waiting: onScreen(),
			idle: usedAt === null ? 1e9 : (performance.now() - usedAt) / 1000, held: pressed,
			cookie: [box.left + box.width / 2, box.top + box.height / 2, box.width / 2]
		};
		if (withSave) {
			const due = Game.toSave;
			news.save = Game.WriteSave(1);
			Game.toSave = due;  // don't swallow the game's own autosave
		}
		reply(news);
	}

	// Catch these kinds of cookies. With `late`, golden and wrath cookies only in their last so many seconds, because
	// the player wants the first go at them.
	function pop(kinds, late) {
		if (!kinds.length || forTheVeil()) return;
		const others = kinds.filter(kind => kind === 'reindeer');
		if (others.length < kinds.length && holdBack('Leaving golden cookies alone while Holobore is in your pantheon.', holobore())) kinds = others;
		for (const s of Game.shimmers.slice()) {
			const kind = kindOf(s);
			if (!kinds.includes(kind) || late > 0 && kind !== 'reindeer' && s.life / Game.fps > late) continue;
			besidesPlayer(() => s.pop());
			reply({ type: 'popped', kind: kind });
		}
	}

	function buy(kind, name, most) {
		const shop = kind === 'building' ? Game.Objects : Game.Upgrades;
		if (!Object.prototype.hasOwnProperty.call(shop, name)) return reply({ type: 'bought', name: name, ok: false });
		const thing = shop[name], price = thing.getPrice();
		let ok = price <= Game.cookies && price <= most;
		if (ok && kind === 'building') {
			const before = thing.amount, buying = Game.buyMode;
			Game.buyMode = 1;  // in Sell mode the game's buy() would sell instead
			try { thing.buy(1); } finally { Game.buyMode = buying; }
			Game.storeToRefresh = 1;  // show prices for the player's mode again
			ok = thing.amount === before + 1;
		} else if (ok) {
			const setAside = Game.Has('Inspired checklist') && thing.isVaulted();
			ok = !!thing.unlocked && !thing.bought && !setAside && NORMAL_POOLS.includes(thing.pool);
			if (ok) { thing.buy(); ok = !!thing.bought; }
		}
		reply({ type: 'bought', name: name, ok: ok, price: price });
	}

	// Open a present, if that leaves enough in the bank.
	function evolve(keep) {
		const before = Game.santaLevel, price = Math.pow(before + 1, before + 1);
		if (!Game.Has('A festive hat') || before >= 14 || Game.cookies - (keep > 0 ? keep : 0) <= price) return;
		const open = Game.specialTab;
		if (!open) Game.specialTab = 'santa';  // the game always opens a panel, and only closes one with a name
		Game.UpgradeSanta();
		if (!open) Game.ToggleSpecialMenu(0);
		if (Game.santaLevel > before) reply({ type: 'present', price: price });
	}

	function fortune() {
		const shown = Game.tickerL.querySelector('.fortune');  // a narrow window hides it
		if (!shown || !Game.TickerEffect || Game.TickerEffect.type !== 'fortune') return;
		const text = shown.textContent.trim();
		Game.tickerL.dispatchEvent(new Event('click'));  // doesn't reach the rest of the page
		reply({ type: 'fortune', ok: true, text: text });
	}

	// Only while ripe. Earlier it can fail, and later the game harvests it by itself.
	function lump() {
		const planted = Game.lumpT, age = Date.now() - planted, had = Game.lumps;
		if (Game.lumpsTotal < 0 || Game.ascensionMode === 1 || age < Game.lumpRipeAge || age >= Game.lumpOverripeAge) return;
		Game.clickLump();
		if (Game.lumpT !== planted) reply({ type: 'lump', amount: Game.lumps - had });
	}

	// ---- Drawing

	// On some Linux desktops a game on another workspace doesn't count as hidden, but gets only about one animation
	// frame a second. Drawing then waits for the next one and blocks everything else, so the game stops drawing until
	// frames come steadily again. A page that really is hidden is left to the game, which doesn't draw either.
	let frameAt = 0, steady = 0, stalled = false;

	function onFrame() {
		const now = Date.now();
		noticeClock(now);
		steady = now - frameAt < 250 ? steady + 1 : 0;
		frameAt = now;
		if (stalled && steady >= 3) {
			stalled = false;
			Game.visible = !document.hidden;
		}
		requestAnimationFrame(onFrame);
		guarded(link, work);
	}

	function checkDrawing(now) {
		if (document.hidden) {
			frameAt = now;
			stalled = false;
		} else if (now - frameAt > 700) {
			stalled = true;
			Game.visible = false;
		}
	}

	// ---- The suite's parts

	// In the order they are offered. A part whose file isn't there is left out.
	const MAKERS = [
		['The cheats', typeof makeBlatant === 'function' && makeBlatant],
		['The unlocks', typeof makeUnlocks === 'function' && makeUnlocks],
		['The autopilot', typeof makeAutopilot === 'function' && makeAutopilot],
		['The minigame helpers', typeof makeMinigames === 'function' && makeMinigames]
	];
	const link = { name: 'The connection' }, hand = { name: 'The clicking' };
	const keeper = { name: 'The vault' }, reader = { name: 'The insight' };
	const parts = [];
	let vault = null, insight = null;
	let wish = null;  // what the player wants, as the bot last said
	let asked = false;  // whether the bot last asked for blatant mode, which may have been refused
	let mode = '';  // what blatant mode is playing on right now: 'copy', 'real', or '' while it is off

	// A part that fails must not stop the others or the game. The player hears about it once.
	function guarded(who, job, otherwise) {
		try {
			return job();
		} catch (problem) {
			who.rest = Date.now() + 5000;
			if (!who.told) say(who.name + " ran into a problem, so some of it may not work: " + (problem && problem.message || problem));
			who.told = true;
			return otherwise;
		}
	}

	function gather() {
		for (const [name, make] of MAKERS) {
			const p = { name: name, running: false, values: '', rest: 0 };
			p.part = make ? guarded(p, () => make(tell, vault), null) : null;
			if (!p.part) continue;
			p.blatant = p.part.tier !== 'autopilot';
			p.items = (p.part.catalogue || []).filter(item => item && typeof item.id === 'string');
			p.presets = p.part.presets || [];
			parts.push(p);
		}
		insight = typeof makeInsight === 'function' ? guarded(reader, () => makeInsight(), null) : null;
	}

	function catalogue() {
		const withTier = key => [].concat(...parts.map(p =>
			p[key].map(thing => Object.assign({}, thing, { tier: p.blatant ? 'blatant' : 'autopilot' }))));
		return { type: 'catalogue', items: withTier('items'), presets: withTier('presets') };
	}

	// The player's choice if it makes sense for this item, or else the default.
	function chosen(item, value) {
		if (item.type === 'toggle') return typeof value === 'boolean' ? value : !!item.default;
		if (item.type === 'range') return Number.isFinite(value) ? Math.min(item.max, Math.max(item.min, value)) : item.default;
		return (item.options || []).some(option => option.value === value) ? value : item.default;
	}

	function halt(p) {
		if (!p.running) return;
		p.running = false;
		guarded(p, () => p.part.stop());
	}

	// Start, change or stop each part, so that it does what the player wants and is allowed to.
	function applyAll() {
		for (const p of parts) {
			if (!wish || p.blatant && !mode) { halt(p); continue; }
			const values = {};
			for (const item of p.items) if (item.type !== 'action') values[item.id] = chosen(item, wish.extras[item.id]);
			const text = JSON.stringify(values);
			if (p.running && p.values === text) continue;
			p.running = true;
			p.values = text;
			guarded(p, () => p.part.apply(values));
		}
	}

	// ---- Blatant mode and the vault

	let held = false;  // whether achievements are kept from Steam
	let swapped = false;  // whether another save was loaded since the bot last looked
	const sandboxed = () => !!vault && guarded(keeper, () => !!vault.sandboxed(), mode === 'copy');

	function hold(on) {
		if (!vault || held === on) return;
		held = on;
		guarded(keeper, () => vault.holdSteam(on));
	}

	// Swap the game for another one. No part may hold on to the old one meanwhile. Loading a save also tells Steam
	// about every achievement in it, which has to wait until it is clear whether that is wanted.
	function exchange(job) {
		parts.forEach(halt);
		hold(true);
		const done = guarded(keeper, job, false);
		if (done) swapped = true;
		return done;
	}

	// Say how something went, unless whoever did it has explained that already.
	function sayUnlessTold(before, text) {
		if (notes === before) say(text);
	}

	function switchOn(to) {
		const refuse = reason => say('Blatant mode stays off' + (reason ? ': ' + reason : '.')), before = notes;
		if (!vault) return refuse('the part that protects your save is missing.');
		if (Game.timedout) return refuse('the game is asleep. Press "Click here" in it to wake it up.');
		const ready = to === 'real'
			? guarded(keeper, () => vault.keep('Before playing for real'), null)
			: exchange(() => vault.enter()) && sandboxed();
		if (!ready) return notes > before ? undefined : refuse(to === 'real' ? "a restore point couldn't be stored." : "your save couldn't be copied.");
		mode = to;
		say(to === 'real' ? 'Blatant is on, for real' : 'Blatant is on, on a copy of your game');
	}

	function switchOff() {
		const was = mode, before = notes;
		parts.filter(p => p.blatant).forEach(halt);
		mode = '';
		if (sandboxed()) {
			exchange(() => vault.leave());
			if (sandboxed()) sayUnlessTold(before, "Your own game couldn't be brought back yet. It is safe, and restarting the game brings it back.");
			else say('Blatant mode is off. Your own game is back.');
		} else if (was) {
			say(was === 'real' ? 'Blatant mode is off. What it changed stays. To undo it, go back to "Before playing for real" under Restore points.' : 'Blatant mode is off, because the copy of your game is gone.');
		}
	}

	// Bring blatant mode and the parts in line with what the player wants.
	function settle() {
		const to = wish && wish.blatant ? (wish.blatant_real ? 'real' : 'copy') : '';
		if (mode !== to || sandboxed() !== (mode === 'copy')) {
			switchOff();
			if (to && !sandboxed()) switchOn(to);
		}
		hold(!!mode && wish.hold_steam);
		if (wish && vault && vault.releaseSteam) guarded(keeper, () => vault.releaseSteam(!wish.hold_steam));
		applyAll();
		listedAt = 0;
		// Tell the bot what came of it, now and not half-way, and show it the other game if there is one. Otherwise it
		// would take blatant mode for refused, or go on with its plans for the old game.
		state(swapped);
		swapped = false;
	}

	let fresh = true;  // nothing was chosen yet since the bot connected
	let untouched = false;  // whether a game worth keeping has never been stored

	// The way back from everything that follows.
	function keepFirst() {
		if (untouched && !mode && !Game.timedout) untouched = !guarded(keeper, () => vault.keep('Before the first start', true), true);
	}

	function choose(values) {
		asked = values.blatant === true;
		wish = {
			blatant: asked && (!fresh || !!mode), blatant_real: values.blatant_real === true,
			hold_steam: values.hold_steam !== false, extras: values.extras || {}
		};
		if (asked && !wish.blatant) say('Blatant mode always starts off. Switch it on again if you want it.');
		untouched = untouched || fresh && !!vault && Game.cookiesEarned > 1e6 && !guarded(keeper, () => vault.list(), [0]).length;
		keepFirst();
		if (values.paused === true) parts.forEach(p => p.part.drop && guarded(p, () => p.part.drop()));
		fresh = false;
		settle();
	}

	function act(id, value) {
		const p = parts.find(p => p.items.some(item => item.id === id && item.type === 'action'));
		if (!p || !wish) return;
		if (Game.timedout) return say('The game is asleep. Press "Click here" in it to wake it up.');
		if (!p.running) return say('Switch on blatant mode first.');
		const plain = typeof value === 'boolean' || Number.isFinite(value) ? value : typeof value === 'string' ? value.slice(0, 200) : undefined;
		const before = notes;
		const done = guarded(p, () => p.part.act(id, plain), false);
		sayUnlessTold(before, done ? (p.items.find(item => item.id === id).label || 'Button') + ': done' : reasons(p)[id] || "That can't be done right now.");
	}

	function useVault(what, id) {
		if (!vault || (what !== 'keep' && what !== 'restore')) return;
		if (Game.timedout) return say('The game is asleep. Press "Click here" in it to wake it up.');
		const before = notes;
		if (what === 'keep') {
			const kept = guarded(keeper, () => vault.keep('Stored by you'), null);
			sayUnlessTold(before, kept ? 'Stored a restore point.' : "The restore point couldn't be stored.");
			listedAt = 0;
			return;
		}
		const done = exchange(() => vault.restore(id));
		sayUnlessTold(before, done ? 'Went back to a restore point. The game from just before that was stored too.' : "That restore point couldn't be loaded.");
		settle();
	}

	// ---- Keeping the parts going, and the bot up to date

	let beatAt = 0, turn = 0, newsAt = 0, newsText = '', points = [], listedAt = 0;

	// Why some of a part's items can't work right now.
	function reasons(p) {
		if (!p.blatant || vault) return guarded(p, () => p.part.unavailable(), null) || {};
		return Object.assign({}, ...p.items.map(item => ({ [item.id]: 'The part that protects your save is missing.' })));
	}

	let clockAt = 0;

	// The computer's clock can be set back, after a journey for example. Then everything noted here moves back with it,
	// or the parts would stand still until the clock has caught up.
	function noticeClock(now) {
		const back = clockAt - now;
		clockAt = now;
		if (back <= 0) return;
		beatAt -= back;
		newsAt -= back;
		listedAt -= back;
		heardAt -= back;
		countedAt -= back;
		wanted.at -= back;
		frameAt -= back;
		if (goneAt) goneAt -= back;
		for (const p of parts) p.rest -= back;
	}

	// Do whatever is due. Every message, timer and animation frame calls this, because a hidden or stalled window
	// can't rely on any one of them.
	function work() {
		const now = Date.now();
		noticeClock(now);
		checkDrawing(now);
		guarded(hand, () => makeClicks(now));
		beat(now);
	}

	// Up to 60 times a second. When the parts have a lot to do, the later ones get their turn next time.
	function beat(now) {
		const start = performance.now();
		if (!wish || now - beatAt < 16) return;
		beatAt = now;
		if (mode === 'copy' && !sandboxed() && !Game.timedout) {
			wish.blatant = false;
			settle();
		}
		for (let n = 0; !Game.timedout && n < parts.length && performance.now() - start < 8; n++) {
			const p = parts[turn++ % parts.length];
			if (p.running && now >= p.rest) guarded(p, () => p.part.tick(now));
		}
		if (now - newsAt >= 1000) report(now);
	}

	function report(now) {
		newsAt = now;
		keepFirst();
		if (now - listedAt > 10000) {  // reading the stored saves takes a while
			listedAt = now;
			points = vault && guarded(keeper, () => vault.list(), null) || [];
		}
		const news = {
			type: 'suite', blatant: !!mode, sandbox: sandboxed(), steam_held: !!vault && guarded(keeper, () => vault.steamHeld(), held),
			unavailable: Object.assign({}, ...parts.map(reasons)), vault: points
		};
		const text = JSON.stringify(news);
		if (text !== newsText) reply(news);
		newsText = text;
	}

	function obey(order) {
		const now = Date.now();
		noticeClock(now);
		const before = heardAt;
		if (now - before >= SILENCE) countedAt = now;  // nothing is owed for a long sleep
		heardAt = now;
		// While the window fell behind, the bot still wanted what it asked for in its last round.
		keepUp(before - wanted.at < 1000);
		if (order.do === 'state') state(!!order.save);
		else if (order.do === 'suite') choose(order.values || {});
		else if (order.do === 'act') act(order.id, order.value);
		else if (order.do === 'vault') useVault(order.what, order.id);
		else if (order.do === 'insight') reply({ type: 'insight', cards: insight && guarded(reader, () => insight.read(), null) || [] });
		else if (order.do === 'pace') setPace(order.rate);
		else if (!ascending() && !Game.timedout) play(order);  // what is earned in sleep mode is lost on waking
		work();  // also for "tick", which is only there to wake the page
	}

	function play(order) {
		if (order.do === 'click' && !forTheVeil()) click();
		else if (order.do === 'pop') {
			const now = Date.now(), late = Number.isFinite(order.late) && order.late > 0 ? order.late : 0;
			wanted = { kinds: Array.isArray(order.kinds) ? order.kinds : [], late: late, at: now };
			// By the next order the game can have moved on by all that it is behind now, and a little more.
			// A cookie that would run out by then is taken now.
			pop(wanted.kinds, late && Math.max(late, (now - Game.time) / 1000 + 0.5));
		}
		else if (order.do === 'buy') buy(order.kind, order.name, order.most);
		else if (order.do === 'evolve') evolve(order.keep);
		else if (order.do === 'fortune') fortune();
		else if (order.do === 'lump') lump();
	}

	// ---- Knowing the bot

	const hex = bytes => Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');

	// A keyed hash (HMAC with SHA-256). The browser's own is missing on some kinds of pages, so it is written out here.
	function proof(who, nonce) {
		const bytes = text => Array.from(unescape(encodeURIComponent(text)), letter => letter.charCodeAt(0));
		const secret = bytes(KEY).concat(Array(64).fill(0)).slice(0, 64);
		const inner = sha256(secret.map(byte => byte ^ 0x36).concat(bytes(who + ' ' + nonce)));
		return hex(sha256(secret.map(byte => byte ^ 0x5c).concat(inner)));
	}

	function sha256(message) {
		const rounds = [], sum = [], part = (number, root) => (Math.pow(number, 1 / root) % 1) * 4294967296 | 0;
		for (let n = 2; rounds.length < 64; n++) {
			let prime = true;
			for (let d = 2; d * d <= n; d++) if (n % d === 0) prime = false;
			if (!prime) continue;
			if (sum.length < 8) sum.push(part(n, 2));
			rounds.push(part(n, 3));
		}
		const data = new Uint8Array(message.length + 72 >> 6 << 6), view = new DataView(data.buffer), words = new Int32Array(64);
		data.set(message);
		data[message.length] = 128;
		view.setUint32(data.length - 4, message.length * 8);
		const turn = (word, by) => word >>> by | word << 32 - by;
		for (let at = 0; at < data.length; at += 64) {
			for (let i = 0; i < 64; i++) {
				const x = words[i - 15], y = words[i - 2];
				words[i] = i < 16 ? view.getInt32(at + i * 4) : words[i - 16] + words[i - 7]
					+ (turn(x, 7) ^ turn(x, 18) ^ x >>> 3) + (turn(y, 17) ^ turn(y, 19) ^ y >>> 10);
			}
			let [a, b, c, d, e, f, g, h] = sum;
			for (let i = 0; i < 64; i++) {
				const t = h + (turn(e, 6) ^ turn(e, 11) ^ turn(e, 25)) + (e & f ^ ~e & g) + rounds[i] + words[i] | 0;
				const u = (turn(a, 2) ^ turn(a, 13) ^ turn(a, 22)) + (a & b ^ a & c ^ b & c) | 0;
				[h, g, f, e, d, c, b, a] = [g, f, e, d + t | 0, c, b, a, t + u | 0];
			}
			[a, b, c, d, e, f, g, h].forEach((word, i) => { sum[i] = sum[i] + word | 0; });
		}
		return [].concat(...sum.map(word => [word >>> 24, word >>> 16 & 255, word >>> 8 & 255, word & 255]));
	}

	// ---- Starting up

	let goneAt = 0;  // when the bot went away

	// Any program on this computer can listen on the port while the bot is off. So both sides show that they know the
	// key without ever saying it, and until the other side has done so, the game tells it nothing and does nothing.
	function connect() {
		const mine = socket = new WebSocket('ws://127.0.0.1:' + PORT);
		const nonce = hex(crypto.getRandomValues(new Uint8Array(16)));
		trusted = false;
		mine.onopen = () => mine.send(JSON.stringify({ type: 'hello', nonce: nonce, version: Game.version }));
		mine.onmessage = event => guarded(link, () => {
			const order = JSON.parse(event.data);
			if (trusted) return obey(order);
			if (order.do !== 'prove' || order.proof !== proof('bot', nonce)) return mine.close();
			mine.send(JSON.stringify({ type: 'proof', proof: proof('game', String(order.nonce)) }));
			trusted = true;
			goneAt = 0;
			made = 0;
			fresh = true;
			newsText = '';
			reply(catalogue());
			unsent.splice(0).forEach(reply);
		});
		mine.onclose = () => {
			trusted = false;
			pace = owed = 0;
			if (wish && !goneAt) goneAt = Date.now();
			setTimeout(connect, 3000);
		};
	}

	// Without the bot nothing may go on by itself, but a short break in the connection changes nothing.
	function onTimer() {
		if (goneAt && Date.now() - goneAt > 5000) {
			goneAt = 0;
			wish = null;
			asked = false;
			settle();
		}
		work();
	}

	// On Steam the save arrives a moment after the mods have started, and until then the game looks brand new. The first
	// time the game is handed a save, even an empty one for a new player, the wait is over.
	function whenLoaded(go) {
		if (typeof App === 'undefined' || !App || Game.loopT) return go();
		const load = Game.LoadSave;
		let waiting = true;
		const ours = Game.LoadSave = function (...args) {
			const loaded = load.apply(this, args);
			if (waiting && args[0] !== undefined) {
				waiting = false;
				if (Game.LoadSave === ours) Game.LoadSave = load;
				go();
			}
			return loaded;
		};
	}

	function begin() {
		if (Game.T < 3) return setTimeout(() => guarded(link, begin), 50);  // the game takes no clicks in its first frames
		gather();
		connect();
		for (const kind of ['mousemove', 'mousedown', 'mouseup', 'wheel', 'keydown']) {
			window.addEventListener(kind, noticePlayer, { capture: true, passive: true });
		}
		window.addEventListener('blur', () => { pressed = false; });  // letting go outside of the game goes unnoticed
		frameAt = Date.now();
		requestAnimationFrame(onFrame);
		setInterval(() => guarded(link, onTimer), 50);
	}

	// The game calls these while it starts, saves and loads. An error that got out of one would stop the game.
	const mod = {
		init: () => { guarded(link, () => whenLoaded(() => guarded(link, begin))); },

		// The vault's mark for a save that was cheated in for real. For any other save nothing may be written at all. An
		// empty text would still leave the mod's name behind, and so would a mark from a save that was loaded earlier.
		save: () => guarded(keeper, () => {
			if (!vault || !vault.saveMark) return;
			const mark = vault.saveMark();
			// Pass it on as it is: the vault gives an object, to tell its own mark from one in a save that was loaded.
			if ((typeof mark === 'string' || mark instanceof String) && mark.length) return mark;
			delete Game.modSaveData[ID];
		}),

		load: text => guarded(keeper, () => { if (vault && vault.loadMark) vault.loadMark(text); })
	};

	// The vault has to be there before the game loads its save, which on Steam comes after this file.
	vault = typeof makeVault === 'function' ? guarded(keeper, () => makeVault(tell), null) : null;
	Game.registerMod(ID, mod);
})();
