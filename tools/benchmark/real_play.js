// Drives the real game's own code as fast as it can go, inside a throwaway headless browser.
// SETUP is replaced with {seed, season, goals}. The clock and the dice are the page's own from here on.
(() => {
	const setup = SETUP;
	Game.Loop = () => {};
	let clock = Date.now(), dice = setup.seed;
	Date.now = () => Math.floor(clock);
	Math.random = () => {
		dice = dice + 0x6D2B79F5 | 0;
		let t = Math.imul(dice ^ dice >>> 15, 1 | dice);
		t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
		return ((t ^ t >>> 14) >>> 0) / 4294967296;
	};
	for (const name of ['particles', 'numbers', 'cookiesound', 'autosave', 'timeout', 'fancy', 'animate', 'milk']) Game.prefs[name] = 0;
	Game.volume = Game.volumeMusic = 0;
	Game.Notify = Game.Popup = Game.SparkleAt = Game.UpdateTicker = () => {};
	Game.WriteSave = () => '';
	Game.baseSeason = Game.season = setup.season;
	Game.killShimmers();

	const goals = setup.goals.slice(), times = {};
	let frames = 0, clicks = 0, lastPurchase = -Infinity;
	const upgrades = Object.values(Game.UpgradesById);
	const news = () => upgrades.reduce((n, u) => n + u.unlocked + u.bought, 0) + 1000 * (Game.AchievementsOwned + Game.santaLevel);

	window.look = () => {
		for (let before = -1; before !== Game.AchievementsOwned;) {  // the game counts a new achievement a frame late
			before = Game.AchievementsOwned;
			Game.milkProgress = before / 25;
			Game.CalculateGains();
		}
		return {
			cookies: Game.cookies, baked: Game.cookiesEarned, amounts: Game.ObjectsById.map(b => b.amount), santa: Game.santaLevel,
			unlocked: upgrades.filter(u => u.unlocked).map(u => u.id), bought: upgrades.filter(u => u.bought).map(u => u.id),
			achievements: Game.AchievementsOwned, golden: Game.goldenClicks, cps: Game.unbuffedCps, seconds: frames / 30, times
		};
	};

	// What the bot does besides buying: catch what is on screen four times a second and visit Santa every five.
	function play() {
		if (frames % 8 === 0) for (const shimmer of Game.shimmers.slice()) shimmer.pop();
		const price = Math.pow(Game.santaLevel + 1, Game.santaLevel + 1);
		if (frames % 150 === 0 && Game.Has('A festive hat') && Game.santaLevel < 14 && Game.cookies > price) Game.UpgradeSanta();
	}

	// Let time pass until the order is bought or there is something new to think about.
	window.follow = order => {
		const before = news();
		for (let n = 1; n <= 3000; n++) {
			clock += 1000 / 30;
			frames++;
			for (clicks += order.clicks / 30; clicks >= 1; clicks--) { Game.lastClick = 0; Game.ClickCookie(0); }
			Game.Logic();
			if (order.catches) play();
			while (goals.length && Game.cookiesEarned >= goals[0]) times[goals.shift()] = frames / 30;
			if (!goals.length) break;
			if (order.name && frames - lastPurchase >= order.gap * 30 && Game.cookies >= order.price) {
				const thing = order.kind === 'building' ? Game.Objects[order.name] : Game.Upgrades[order.name];
				const price = thing.getPrice();
				if (Math.abs(price / order.price - 1) > 1e-9) throw Error(order.name + ' costs ' + price + ', not ' + order.price);
				thing.buy(1);
				lastPurchase = frames;
				break;
			}
			if (n % 5 === 0 && news() !== before) break;
		}
		return look();
	};
	return 1;
})()
