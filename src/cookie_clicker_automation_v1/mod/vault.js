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
