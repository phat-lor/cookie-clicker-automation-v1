// ==UserScript==
// @name         Cookie Clicker Automation v1
// @namespace    cookie-clicker-automation-v1
// @version      1.0
// @description  Plays the dull parts of Cookie Clicker fairly. Autopilot and a blatant mode are there if you switch them on.
// @match        *://orteil.dashnet.org/cookieclicker/
// @match        *://cookieclicker.eu/cookieclicker/
// @run-at       document-idle
// @noframes
// @grant        none
// ==/UserScript==

(function () {

function makeVault(tell) {
	// Restore points, and the sandbox: a copy of the game to play on while the real save is locked.
	// Make it as soon as the script runs. The game tells Steam about achievements when it loads its save, a moment later.
	// On top of the contract there are:
	//   cheating(on)          told by the cheats whenever they really do something, and when they stop
	//   releaseSteam(yes)     whether the player lets Steam have the achievements of a cheated save after all
	//   steamHeld()           whether achievements are kept from Steam right now
	//   saveMark(), loadMark(text)   for the save and load functions of our mod
	//   stop()                takes everything out of the game again

	const MOST = 8;
	const OURS = 'cookie clicker automation v1 ';
	const POINTS = OURS + 'vault ' + Game.SaveTo, TIMES = OURS + 'times ' + Game.SaveTo;
	const SAVES = 'CookieClickerGame';  // the names of the game's saves, and of its own backups, all start like this
	const steam = typeof App !== 'undefined' && App ? App : null;

	const note = text => tell({ type: 'note', kind: 'vault', text: text });

	function read(key) {
		try { return localStorage.getItem(key); } catch (problem) { return null; }
	}

	function write(key, text) {
		try { localStorage.setItem(key, text); } catch (problem) { /* full or blocked */ }
		return read(key) === text;
	}

	function remove(key) {
		try { localStorage.removeItem(key); } catch (problem) { /* blocked */ }
	}

	// ---- Saves as text

	/** The game as a save string. Asking for one makes the game forget a save that is due, so that is put back. */
	function pack() {
		const due = Game.toSave;
		try { return Game.WriteSave(1); } finally { Game.toSave = due; }
	}

	/** The sections of a save string, or null if it isn't one that the game could load. */
	function open(text) {
		const sections = b64_to_utf8(unescape(text || '').split('!END!')[0]).split('|');
		return sections.length >= 5 && parseFloat(sections[0]) > 1 ? sections : null;
	}

	/** When the run and the whole game were started, and when it was saved. */
	const dates = text => open(text)[2].split(';').map(date => parseInt(date));

	/** Whether a save belongs to the game that is running. */
	const sameGame = text => Object.is(dates(text)[1], Game.fullDate);

	/** Whether a save has been cheated in: there is a word in it, or it is from a time of cheating. */
	const isCheated = text => (open(text)[9] || '').split(';').includes(MOD + ':' + WORD) || cheatedAt(dates(text)[2]);

	/** Why the game can't be saved or swapped for another one right now, or ''. */
	function busy() {
		if (!Game.ready || Object.values(Game.Objects).some(me => me.minigameLoading)) return 'The game is still loading. Try again in a moment.';
		if (Game.OnAscend || Game.AscendTimer > 0) return 'Finish ascending first.';
		// On Steam the save arrives a while after the start. Until then the game looks brand new, and saving that would
		// wipe the real one. The game itself waits for a minute before it saves.
		if (!steam || !(Game.fullDate > performance.timeOrigin - 5000)) return '';
		const found = read(Game.SaveTo), stranger = found && open(found) && !sameGame(found);
		return stranger || Game.T < 60 * Game.fps ? 'The game is still loading its save. Try again in a minute.' : '';
	}

	// ---- Restore points

	function points() {
		try {
			return (JSON.parse(read(POINTS)) || []).filter(point => point && typeof point.save === 'string');
		} catch (problem) {
			return [];
		}
	}

	const list = () => points().map(({ id, time, label, cookies, cheated }) => ({ id, time, label, cookies, cheated }));

	/** Drop the oldest point, automatic ones first. The newest fair one always stays, because it is the way back. */
	function thin(all, spare) {
		const fair = all.find(point => !point.cheated);
		const others = all.slice(1).reverse().filter(point => point !== fair && point.id !== spare);
		const old = others.find(point => point.auto) || others[0];
		if (old) all.splice(all.indexOf(old), 1);
		return !!old;
	}

	/** Store a save as the newest point. Returns its id, or null if there is no room for it. */
	function add(save, label, auto, spare) {
		const all = points(), time = Date.now(), sections = open(save);
		if (!sections) return null;
		let id = time.toString(36);
		while (all.some(point => point.id === id)) id += 'x';
		const cookies = parseFloat(sections[4]), cheated = isCheated(save);
		if (cheated) label += ' (cheated)';
		all.unshift({ id, time, label, cookies: isFinite(cookies) ? cookies : 0, cheated, auto, save });
		while (all.length > MOST || !write(POINTS, JSON.stringify(all))) if (!thin(all, spare)) return null;
		return id;
	}

	const OWN = ['Stored by you', 'Kept by you'];  // restore points that the player made go last when it gets full

	/** Store a restore point. Returns its id, or null if that wasn't possible, and says why unless it is to be quiet. */
	function keep(label, quiet) {
		const why = busy(), name = String(label || 'Restore point').slice(0, 60);
		if (why) { if (!quiet) note(why); return null; }
		return add(pack(), name, !OWN.includes(name));
	}

	/** Go back to a restore point. The game as it is now is stored first. */
	function restore(id) {
		const point = points().find(point => point.id === id), why = busy();
		if (why) note(why);
		return !why && !!point && !!open(point.save) && goTo(point.save, 'Before going back', id);
	}

	/** Go on with another save, after storing the running game as a restore point with this label. */
	function goTo(save, label, spare) {
		const now = pack();
		if (!add(now, label, true, spare)) {
			note('There is no room to store the game as it is now, so nothing was changed.');
			return false;
		}
		const done = load(save);
		if (done) Game.WriteSave();
		else if (load(now)) note("That save can't be loaded, so nothing was changed.");
		else startAgain(now);
		return done;
	}

	// ---- Loading a save into the running game

	/** Leave the heavenly screen and any open question. Answered later, they would reset or wipe the wrong game. */
	function comeDown() {
		Game.ClosePrompt();
		Game.OnAscend = Game.AscendTimer = Game.nextAscensionMode = Game.DebuggingPrestige = 0;
		for (const name of ['ascending', 'ascendIntro']) Game.removeClass(name);
		Game.ascendUpgradesl.innerHTML = '';
		Game.resize();
	}

	const FORGOTTEN = [
		'PARTY', 'sesame', 'debugTimersOn', 'autoclickerDetected', 'promptConfirmFunc',
		'cookiesd', 'heavenlyChipsDisplayed', 'milkHd', 'ascendMeterPercent'  // these creep after the real numbers, and never get back from Infinity
	];

	/** Empty the bakery the way wiping a save does, and forget what only lasts until the game is closed. */
	function clearOut() {
		for (const name of FORGOTTEN) Game[name] = 0;
		for (const name of ['filter', 'webkitFilter', 'transform']) Game.l.style[name] = '';
		l('debug').style.display = 'none';
		Game.CloseNotes();
		for (const me of Object.values(Game.Achievements)) me.won = 0;
		for (const me of Object.values(Game.Objects)) me.level = 0;
		Game.Reset(1);
		Game.modSaveData = {};
	}

	/** Load a save as if the game had just been started with it, so nothing from before stays behind. */
	function load(text) {
		if (!open(text)) return false;  // look before anything is emptied
		const popups = Game.popups;
		swapping = true;  // the game tells Steam about every achievement in a save it loads, and it isn't clear yet whether it may
		apply();
		try {
			comeDown();
			Game.popups = 0;  // the reset would say goodbye to your cookies
			clearOut();
			Game.popups = popups;
			if (Game.LoadSave(text, true) !== true) return false;
			dropLateSpells();
			judge();
			stainReal();  // in case the cheats are still running
			if (Game.onMenu) Game.UpdateMenu();  // its buttons still belong to the game before
			return true;
		} catch (problem) {
			console.error(problem);
			return false;
		} finally {
			Game.popups = popups;
			swapping = false;
			apply();
		}
	}

	/** Gambler's Fever Dream casts another spell a second later. One from the game before must not reach this one. */
	function dropLateSpells() {
		const tower = Game.Objects['Wizard tower'].minigame;
		if (!tower || !tower.castSpell) return;
		const cast = tower.castSpell, known = Object.values(tower.spells);  // made anew when the bakery was emptied
		const guard = function (spell) { return known.includes(spell) ? cast.apply(this, arguments) : true; };
		tower.castSpell = guard;
		setTimeout(() => { if (tower.castSpell === guard) tower.castSpell = cast; }, 3000);
	}

	/** The last way out: the running game is broken, so lock the real save and start the page again from it. */
	function startAgain(save) {
		note('Something in the game is broken, so it is starting again with your real save.');
		setTimeout(() => steam ? steam.reload() : location.reload(), 500);
		if (real !== null) return;
		write(Game.SaveTo, save);
		if (steam) steam.save(save);
		lock(save);
		apply();  // Steam hears nothing more from this broken game
	}

	// ---- The sandbox

	let real = null;  // the player's own save while the sandbox is on
	let copy = null;  // the latest save of the sandbox
	let round = 0;  // answers that belong to an earlier round are ignored
	let caught = 0;  // messages that were kept from Steam
	let undo = [];

	// Everything that Steam's version writes goes through one global function that isn't on the window. Another file
	// may have a send() of its own, and only code outside of this function is sure to reach the right one.
	const bridge = {
		get send() { return new Function('return typeof send === "function" ? send : null')(); },
		set send(next) { new Function('next', 'send = next')(next); }
	};
	const STEAM_WRITES = /save|backup|purge|wipe|reset|update presence/;

	/** Stand in for one of the game's functions until the sandbox ends. */
	function redirect(owner, name, ours) {
		const old = owner[name];
		if (typeof old !== 'function') throw new Error(name + ' is missing');
		const guard = function (...args) { return real === null ? old.apply(this, args) : ours.call(this, old, args); };
		owner[name] = guard;
		undo.push(() => { if (owner[name] === guard) owner[name] = old; });
	}

	/** From here on nothing reaches the real save. The game saves to the copy, and loads from it when it wakes up. */
	function lock(save) {
		real = copy = save;
		redirect(Game, 'WriteSave', (old, [type]) => {
			if (type) return old.call(Game, type);
			copy = old.call(Game, 1);
			if (document.hasFocus()) Game.Notify('Copy saved', 'Your real game stays as it was.', '', 1, 1);
		});
		redirect(Game, 'LoadSave', (old, args) => old.apply(Game, args[0] === undefined ? [copy, true] : args));

		const locked = (store, key) => store === localStorage && (String(key).startsWith(SAVES) || key === Game.SaveTo);
		for (const name of ['setItem', 'removeItem']) {
			redirect(Storage.prototype, name, function (old, args) { if (!locked(this, args[0])) return old.apply(this, args); });
		}
		redirect(Storage.prototype, 'clear', function (old) {
			if (this !== localStorage) return old.call(this);
			for (const key of Object.keys(this)) if (!key.startsWith(OURS)) this.removeItem(key);
		});
		if (steam) lockSteam();
	}

	function lockSteam() {
		redirect(bridge, 'send', (old, [message, answer]) => {
			const id = String(message && message.id || message), mine = round;
			if (STEAM_WRITES.test(id)) {
				caught++;
				if (answer && message.data !== '') setTimeout(answer, 0);  // the game waits for it before it reloads or quits
				return;
			}
			// A save that was asked for in the sandbox must not arrive after it.
			const reply = answer && /load|read/.test(id) ? data => { if (mine === round) answer(data); } : answer;
			return old(message, reply);
		});
		// After an import the game writes the save and restarts. In the sandbox it can simply go on.
		if (steam.onImportSave) redirect(steam, 'onImportSave', (old, [done, save]) => { if (done) copy = String(save); });
	}

	function unlock() {
		undo.reverse().forEach(putBack => putBack());
		undo = [];
		real = null;
		round++;
	}

	/** Try the lock with something harmless before trusting it. */
	function holds() {
		const probe = SAVES + ' lock test';
		localStorageSet(probe, '1');
		if (read(probe) !== null) { remove(probe); return false; }
		if (!steam) return true;
		const saving = Game.isSaving;  // the real save may still be on its way to the cloud, and quitting has to wait for it
		caught = 0;
		steam.save('');  // the app ignores an empty save and never answers
		Game.isSaving = saving;
		return caught > 0;
	}

	/** Save the real game the normal way and make sure that it arrived. Returns the save, or null. */
	function saveForReal() {
		const text = pack(), test = OURS + 'room';
		Game.WriteSave();
		while (read(Game.SaveTo) !== text && !write(Game.SaveTo, text)) {
			const room = write(test, text), all = points();
			remove(test);
			// If the storage is full, old restore points make room. Otherwise something else is in the way.
			if (room || !thin(all) || !write(POINTS, JSON.stringify(all))) return null;
		}
		return text;
	}

	/** Lock the real save away and go on with a copy. Returns whether the sandbox is on. */
	function enter() {
		if (real !== null) return true;
		const refuse = why => { note(why); return false; };
		const why = busy(), found = read(Game.SaveTo);
		if (why) return refuse(why);
		if (found && open(found) && !sameGame(found)) add(found, 'Another game, found in the save', true);
		const save = saveForReal();
		if (!save) return refuse("The game can't save itself, so there would be nothing to go back to. Its storage may be full.");
		try {
			lock(save);
			if (!holds()) throw new Error('The lock does not hold');
		} catch (problem) {
			console.error(problem);
			unlock();
			return refuse("Your real save can't be locked in this version of the game.");
		}
		writeDown(true, true);
		apply();
		add(real, 'Before blatant mode', true);
		return true;
	}

	/** Bring the real game back. If that goes wrong the save stays locked, and the page starts again from it. */
	function leave() {
		if (real === null) return true;
		const found = read(Game.SaveTo);
		if (found && found !== real && open(found)) add(found, 'Saved by another window', true);
		if (!load(real)) {
			startAgain();  // still locked
			return false;
		}
		unlock();
		judge();
		return true;
	}

	// ---- Steam achievements

	// Steam can't take achievements back, and the game sends every one in a save whenever it loads it. So when the
	// player cheats for real, the save gets a word in the place that the game keeps for mods. It goes wherever the save
	// goes, and the game hands it out before it talks to Steam. Saves of the copy get no word. The times of cheating
	// are written down too, so an export of the copy is known by its date if it ever becomes the real game.
	const MOD = 'cookie clicker automation v1', WORD = 'cheated';
	const record = { times: [], released: false };  // times are [from, to, on a copy], and `to` is null while one goes on
	let stained = false;  // whether the player's own game has been cheated in
	let forReal = false;  // and whether that was playing for real. Only then the save gets the word.
	let hold = false, cheats = false;  // what the host asks for, and whether the cheats are at work
	let swapping = false;  // while a save is being loaded
	let seen = null;  // the game that has been judged last
	let stopped = false;

	function recall() {
		try {
			const kept = JSON.parse(read(TIMES));
			if (kept && Array.isArray(kept.times)) Object.assign(record, kept);
		} catch (problem) { /* not ours */ }
	}

	const cheatedAt = date => record.times.some(([from, to]) => date >= from && (to === null || date <= to));
	const goingOn = () => record.times.length > 0 && record.times[record.times.length - 1][1] === null;

	/** Saves are cheated ones from now on, or no longer. The game's clock moves on a bit, so no save is on both sides. */
	function writeDown(cheated, onCopy) {
		recall();
		if (cheated === goingOn()) return;
		const now = Math.floor(Game.time);
		if (cheated) record.times.push([now + 1, null, !!onCopy]);
		else record.times[record.times.length - 1][1] = now;
		record.times.splice(0, record.times.length - 200);
		Game.time = Math.max(Date.now(), now + 1);
		write(TIMES, JSON.stringify(record));
	}

	function setWord() {
		// It knows its game, so it can be told from a word that is left over from the game before.
		if (forReal && !record.released) Game.modSaveData[MOD] = Object.assign(new String(WORD), { game: Game.vault });
		else delete Game.modSaveData[MOD];
	}

	/** Look once at each save of the player's own that is loaded. */
	function judge() {
		if (real !== null || seen === Game.vault) return;
		const first = seen === null, surprise = !goingOn(), word = Game.modSaveData[MOD];
		if (first && steam) rescue();
		seen = Game.vault;  // the game makes this list anew for every save
		// Two of our mods may each have a vault, and the other one can have looked at this game first.
		forReal = word === WORD || !!word && word.game === Game.vault || first && String(word) === WORD;
		stained = forReal || cheatedAt(Game.lastDate);
		setWord();
		writeDown(stained);
		apply();
		if (!stained || !surprise || swapping || !steam || first && takeOwn() || record.released) return;
		note('This save has been cheated in, so Steam gets no achievements from it.');
	}

	/** The browser writes its storage down up to a minute late, so a crash can lose the newest restore points. The game's
	 *  own save in there is from before then too. If it differs from the save file, it is worth keeping. */
	function rescue() {
		const own = read(Game.SaveTo);
		if (own && open(own) && sameGame(own) && dates(own)[2] !== Game.lastDate) add(own, 'Found after the game stopped', true);
	}

	/** After going back, Steam Cloud may still have the cheated save. It has more cookies, so the game prefers it. */
	function takeOwn() {
		const own = read(Game.SaveTo);
		if (!own || !open(own) || !sameGame(own) || isCheated(own) || dates(own)[2] <= Game.lastDate) return false;
		const swapOver = () => {
			if (stopped || !stained) return;
			if (busy()) setTimeout(swapOver, 50);
			else if (real === null && goTo(own, 'From Steam Cloud')) note('Steam Cloud still had the save you went back from. Your own latest one is back.');
		};
		setTimeout(swapOver, 0);  // once the game is done with loading this one
		return true;
	}

	/** Shut the achievements off from Steam, or let them through again. What the game allowed before is kept right next to
	 *  its own switch, because two of our mods may have a vault each until one of them steps aside. */
	function apply() {
		if (!steam) return;
		const closed = hold || swapping || real !== null || stained && !record.released;  // what is won on a copy is never for Steam
		if (closed === steamHeld()) return;
		if (closed) {
			steam.allowedBefore = steam.allowSteamAchievs;
			steam.allowSteamAchievs = false;
		} else {
			steam.allowSteamAchievs = steam.allowedBefore;
			delete steam.allowedBefore;
		}
	}

	const steamHeld = () => !!steam && 'allowedBefore' in steam;

	/** Whatever the cheats do now, they do to the player's own game. */
	function stainReal() {
		if (!cheats || real !== null) return;
		stained = forReal = true;
		writeDown(true);
		setWord();
		apply();
	}

	/** The first time, the host may still be about to start the sandbox, so look once it is done. */
	function cheating(on) {
		if (cheats) stainReal();
		else if (on) setTimeout(stainReal, 0);
		cheats = !!on;
	}

	function holdSteam(on) {
		hold = !!on;
		apply();
	}

	function releaseSteam(yes) {
		if (record.released !== !!yes) {
			record.released = !!yes;
			write(TIMES, JSON.stringify(record));
		}
		if (real === null) setWord();
		stainReal();
		apply();
	}

	/** A wiped save is a new game, and a fair one. 2.058 also wipes before it reads an import, even if that turns out to be bad. */
	function startOver(hard) {
		try {
			if (!hard || swapping || real !== null) return;
			const last = read(Game.SaveTo);
			if (last) add(last, 'Before starting over', true);
			seen = Game.vault;
			stained = forReal = false;
			setWord();
			writeDown(false);
			stainReal();
			apply();
		} catch (problem) {
			console.error(problem);  // an error in a hook would stop the game
		}
	}

	/** Take everything out of the game again, the copy first. Returns whether that worked. A cheated save stays shut off
	 *  from Steam until the game is started again. The guard against late spells goes by itself after three seconds. */
	function stop() {
		if (stopped) return true;
		if (!leave()) return false;  // the page starts again in a moment, and the real save stays locked until then
		stopped = true;
		Game.removeHook('reset', startOver);
		if (steam && steam.justLoadedSave === lookFirst) steam.justLoadedSave = tellSteam;
		cheats = hold = false;
		apply();
		return true;
	}

	recall();
	const latest = record.times[record.times.length - 1];
	if (latest && latest[1] === null && latest[2]) {  // a copy that was cut off, so it ended when this page began
		latest[1] = Math.floor(performance.timeOrigin);
		write(TIMES, JSON.stringify(record));
	}
	Game.registerHook('reset', startOver);
	// The game calls this after loading any save, to tell Steam what is in it. Look at the save first.
	const tellSteam = steam && steam.justLoadedSave;
	function lookFirst() {
		try {
			if (!stopped) judge();
		} catch (problem) {
			console.error(problem);
			return false;  // when in doubt, tell nothing
		}
		return tellSteam.apply(this, arguments);
	}
	if (tellSteam) steam.justLoadedSave = lookFirst;
	if (Game.loopT) judge();  // the save was loaded before this script
	return {
		list, keep, restore, sandboxed: () => real !== null, enter, leave, holdSteam, cheating, releaseSteam, steamHeld,
		saveMark: () => Game.modSaveData[MOD], loadMark: judge, stop
	};
}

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

// Cookie Clicker Automation v1, the browser version.
// Out of the box it plays fair: it clicks, catches cookies, and buys with cookies in the bank.
// Autopilot and blatant mode are extras that stay off until you switch them on.
// It talks to no other site. All it loads are the game's own pictures, from the game's own server.
// To stop it: CookieClickerAutomation.stop()
(function () {
	'use strict';
	const VERSION = '1.0', HOST = 'userscript';  // console, userscript or steam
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

})();
