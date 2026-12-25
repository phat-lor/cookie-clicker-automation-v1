# Move the helper inside the game

**Build one helper that runs inside the game's own page, with three separate levels: fair help that is on by default, an autopilot you switch on, and cheats that only ever run on a copy of your save.** The same code can be a mod on Steam and a script in the browser, with the Python app as its remote control. Working from inside is what should keep it going while the game is minimised or covered, and golden cookies and reindeer then come from the game's own list instead of being hunted in a picture. Players mostly want to be told when something happens and what to buy, and to hand over the clicking, the garden and the stock market. Their clearest regrets are about cheats that gave away achievements. For the glass look, what matters most is a tint that gets stronger where the picture behind it is bright. None of this has been tried in the running game yet: it comes from the code of both versions, player posts and small calculations. So start with two quick checks: that a mod loads on your PC, and that the game keeps running on another workspace.

## Players want alerts and advice first, cheats least

| Level | What it should do | How many want something like it |
|---|---|---|
| **Fair help**, on by default | Alert you to golden cookies, reindeer and fortunes, and catch the ones you miss. Show what to buy next and when it pays off. Click 10 times a second. Show one strip of timers. Keep dated save backups | Purchase advice: 207,000 subscribers, led by [Cookie Monster](https://steamcommunity.com/sharedfiles/filedetails/?id=2685721341). Golden cookies: 114,000, led by [FortuneHelper](https://steamcommunity.com/sharedfiles/filedetails/?id=2693901672) |
| **Autopilot**, when you switch it on | Play by the rules, using only what you could see yourself: golden cookies at once, garden, stocks, buying within your limits, rebuying after a restart | All-in-one automation: 239,000, led by [Cookie Assistant](https://steamcommunity.com/sharedfiles/filedetails/?id=2685537882). Garden: 131,000. Stocks: 112,000 |
| **Cheats**, on a copy of the save | Speed up time, make golden cookies and boosts, add cookies or lumps, jump to a stage, practise combos for a score | Open cheats: 75,500, led by [The Console](https://steamcommunity.com/sharedfiles/filedetails/?id=3213832179) |

These are Steam subscribers on 25 December 2026 across 142 mods ([totals and method][want]). They show interest, not daily use, and one person can count several times.

**Two defaults protect the fun.** Start buying on "Ask me". Your bot currently [buys automatically by default][settings], yet choosing is the heart of the genre: a [study of 66 idle games](https://par.nsf.gov/servlets/purl/10061230) says they move players "from playing to planning". And give yourself the first go at golden cookies, with an alert at once and a click from the helper only in the last few seconds. That is my suggestion, not something anyone measured. It answers the strongest objection found, that [combos are meant to reward being there](https://steamcommunity.com/app/1454400/discussions/0/3044985412473041497/).

**The speed limit is the game's, not the bot's.** It [ignores clicks less than 20 milliseconds apart][src] (line 4770), so 50 a second is the most that counts, and your bot's 45 is a small safety margin. Going over 15 a second earns the "Uncanny clicker" achievement and nothing worse. Speed does shorten the game: a rough model put the first ascension at [about 56 hours at 8 clicks a second and 22 at 50][first], and either could be off by half. Use 10 for fair help, up to 50 on autopilot, and keep anything faster for cheats.

**Cheats need one hard rule: never write the cheated game to the normal save.** [C-Sandbox](https://steamcommunity.com/sharedfiles/filedetails/?id=3789272794) shows how: it opens a new save, leaves the real one untouched and returns to it on exit. The reason is Steam. When a save loads without a mod that blocks it, the game [sends every achievement won in that save to Steam][steam] (line 124), and restoring your own save does not take them back; players point to [outside tools](https://steamcommunity.com/app/1454400/discussions/0/5086242673967933223/) for that. From the code, a mod can [switch that sending off while it runs][steam] (line 133), but it must also hold back autosave, which [writes the file and the cloud copy][src] (line 2853). Test this hardest, because a Steam practice mod [has been reported](https://docs.google.com/document/d/178UEqEgOy6M3DsiGmhan68k6fepBpShuiBPQoscSlco/mobilebasic) to unlock real achievements.

**Leave out** an "unlock everything" button, which one player [pressed and then warned others about](https://steamcommunity.com/app/1454400/discussions/0/5086242673967933223/), and endless amounts, because some saves [stayed stuck on Infinity](https://steamcommunity.com/app/1454400/discussions/0/3833171151470778017/) even after a wipe.

## Good late play is about timing, so let the helper watch the clock

Your game showed about 2 billion cookies on 25 December, so only the sugar lump and Christmas advice matters yet. The rest is what the helper should know for later. It is written for Steam 2.053.

| Part of the game | Play it like this | Watch out for |
|---|---|---|
| **Ascending** (restarting for a permanent bonus called prestige) | First at 365 prestige, then about 2,550, then 14,851 ([wiki](https://cookieclicker.wiki.gg/wiki/Ascension_guide)). Later, go when it would at least double and the run has slowed | Cookies inside unpopped wrinklers are lost ([code][src], line 3532), and so are your stocks ([code][mkt], line 779). Fill your permanent upgrade slot before you start the new run |
| **Sugar lumps** (about one a day) | Pick at 23 hours, when ripe. Spend one each on Wizard tower, Temple, Farm and Bank, then Farm to 9, Cursor to 12, then keep 100 ([wiki](https://cookieclicker.wiki.gg/wiki/Sugar_Lump)) | Between 20 and 23 hours, half the picks give nothing ([code][src], line 4474). Spending asks for no confirmation by default (line 2176) |
| **Spells** (Grimoire) | Cast Force the Hand of Fate during a Frenzy. With 55 to 57 level 1 Wizard towers it is ready about every 21 minutes ([wiki](https://cookieclicker.wiki.gg/wiki/Grimoire)) | It backfires 15% of the time, plus 15% for each golden cookie on screen ([code][gri], lines 46 and 291) |
| **Stock market** | Buy a good when it is at or below half its usual price plus $5 and has just risen. Sell when it is $8 below its peak and you are in profit ([model][late]) | Profit fills the bank but normally adds no prestige ([code][mkt], line 253) |
| **Garden** | Grow it for permanent upgrades and lumps, not income. Harvest each new plant when mature to keep its seed | Seeds cost up to 7 times more during a Frenzy ([code][gar], line 1100). Sacrificing gives 10 lumps but wipes every seed except wheat (line 1509) |
| **Spirits** (Pantheon) | Set them once and leave them. Mokalsium, Jeremy and Muridal suit anyone who catches golden cookies ([reasoning][late]) | Holobore leaves, and uses up all your swaps, when any golden cookie is clicked ([code][src], line 5421) |
| **Wrinklers** | Let them feed: ten return about [6 times your idle income](https://cookieclicker.wiki.gg/wiki/Wrinkler). Pop them before ascending | The grandmas' uprising that brings them starts with "One mind" and has no calm button until its last step, "Elder Pact" ([code][src], line 14225) |
| **Seasons** | Do Christmas early in each run, for Santa's gifts. It ends on 31 December, but Santa stays once you own "A festive hat" ([code][src], line 14698) | Reindeer only come at Christmas (line 5836). Each season switch in a run costs more than the last (line 12443) |
| **Dragon** (after your first ascension) | Train the first aura straight away: 31 million cookies in all ([code][src], line 14774) | Later auras cost 100 buildings each. As a rule of thumb, wait until you can rebuild them in ten minutes |

**The stock market is the best chore to hand over.** I rebuilt the game's price formula separately and matched the notes: this rule earns about 40% more than the best fixed price targets. With 100 units of every good, that is roughly 5 times your basic income, with about 8 hours of income tied up on average. The [wiki](https://cookieclicker.wiki.gg/wiki/Stock_Market) calls the market a lot of time for little gain, which is fair next to big combos but not next to idle income. Peeking at the hidden price trend added only about 16%, so playing honestly costs little.

**Leave two calls to the player: ascending, and starting the grandmas' uprising.** Advice on the second conflicts. The [wiki](https://cookieclicker.wiki.gg/wiki/Grandmapocalypse) sends idle players to its last stage, while a [model made for these notes][late] favoured stopping at the first once you own "Get lucky".

An autopilot also needs a few don'ts: no golden cookie clicks while Holobore is in place, no planting during a boost, no Chocolate egg until just before ascending ([it pays 5% of your bank][src], line 10400), and no big-cookie clicks in a run where you want "Neverclick". [Big combo guides](https://docs.google.com/document/d/178UEqEgOy6M3DsiGmhan68k6fepBpShuiBPQoscSlco/mobilebasic) rely on seeing future spells, so they belong in practice mode.

## Code inside the page should keep working when the window is hidden

A game on a second monitor is simply visible, so nothing slows down. Hidden windows are where systems differ.

| Where you play | What happens when the game is hidden | How sure |
|---|---|---|
| **Steam on Windows**: minimised, covered, other desktop or locked | It slows to one update a second but **loses nothing**, because the game catches up on [5 seconds at a time][src] (line 16788) | High, read in code |
| **Steam on Mac**: minimised, covered or on another Space | The same | Medium, only the Windows build was inspected |
| **Steam on Linux**, minimised on KDE or GNOME | The same | Medium |
| **Steam on Linux**, on another workspace: your Hyprland setup, GNOME, and KDE before 6.6 | The game thinks it is still in view. Its drawing can stall, and clicks and income with it | Low, **test first** |
| **Chrome or Edge**, hidden tab | After about a minute the page wakes only [once a minute](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/scheduler/common/features.h). Income falls to about 8% unless the script keeps the game going | High for the rule; the 8% is a calculation |
| **Firefox**, hidden tab | About once a second, with [longer pauses possible](https://github.com/mozilla-firefox/firefox/blob/release/modules/libpref/init/StaticPrefList.yaml) | Medium |
| **Safari 18 or later**, hidden tab | The whole tab [can be suspended](https://github.com/WebKit/WebKit/commit/7cd42ac1d51cd7b8c245caf7e61f58173017d7f1), though the game's changing title may spare it | Low, test before promising it |

**Let the page do the clicking and keep its own count.** Python should send only on, off and the speed, and the mod works out how many clicks it owes from the time that has passed. One message per click is fragile, because messages that arrive in a bunch break the 20 millisecond rule. In a model where the page is stuck for most of every second, 2 of 40 clicks counted that way, against all 40 with a tally. Catching up means clearing the game's 20 millisecond timer between clicks, so hold the average at 50 a second or less to stay fair.

The mod's clock should be a background timer (a Web Worker), which [current browsers do not slow down][hidden] the way they slow page timers. In Chrome and Edge it must also keep the game's own loop running. On Steam, keep one live connection (a WebSocket) open to Python, because the game's old engine then [lifts its limit on processor time](https://github.com/chromium/chromium/blob/87.0.4280.141/third_party/blink/renderer/modules/websockets/websocket_channel_impl.cc) for hidden pages. No game files need patching.

Today's bot cannot work this way. It [photographs the window and clicks through Linux's X11 system][window], so it needs Linux and a window it can see. Working inside also suits reindeer, which cross the screen in [4 seconds][src] (line 5762).

**Hyprland is the case to worry about.** It has no real minimise, so hiding the game means another workspace. KDE's developers [describe games freezing this way](https://github.com/KDE/kwin/blob/v6.6.0/src/x11window.cpp) and worked around it in version 6.6. A likely fix is small but untested: when no frame has been drawn for a second, the mod tells the game it is hidden, so it stops drawing and has nothing to wait for.

## One script can serve both versions, with six exceptions

The web's 2.058 is a small ["housekeeping" update](https://cookieclicker.wiki.gg/wiki/Version_History) from January 2026. It has [one new upgrade][web] (line 12680), different drop odds and some fixes, but no new building or minigame, so most advice holds for both.

| Difference | Steam 2.053 | Web 2.058 | What the script should do |
|---|---|---|---|
| Starting up | Mods load before the save | Mods added too early are [silently dropped][web] (line 17286) | On the web, wait until the game says it is ready |
| **Importing a save** | A bad code is refused and [nothing changes][src] (line 2621) | The game is [wiped first][web], then the code is read (line 2848) | Check the code and keep a copy before every import |
| Santa's bag, "+10% random drops" | Halloween cookie odds jump from [5% to 13.6%][src] (line 5182) | They go from 5% to only [5.5%][web] (line 14842) | Give season advice per version |
| Browser engine | [Chromium 87, from 2020](https://www.electronjs.org/blog/electron-11-0) | Whatever you use | Avoid newer JavaScript and CSS |
| Achievements | Mods [block Steam achievements][readme] unless they declare themselves fair | Adding a mod [wins the harmless "Third-party" one][web] (line 1156) | Declare the first two levels fair, and block in cheat mode |
| Code clicking a golden cookie twice | [Pays twice][src] (line 5225) | The second click is [ignored][web] (line 5463) | Check it is still on screen |

**Treat the two as separate bakeries.** Steam refuses a web save because its version is newer. [Players report](https://steamcommunity.com/app/1454400/discussions/0/762934064830227407/) that changing the version number inside the decoded save works, but that is unofficial. The script must also catch its own errors, because [one uncaught error in a mod][src] can stop the game until you reload (lines 1110 and 16840). In Chrome 138 or later, the browser version also needs ["Allow User Scripts"](https://developer.chrome.com/docs/extensions/reference/api/userScripts) switched on for the extension that runs it.

## Glass stays readable when the tint follows the picture

**Copy Apple's "regular" glass, not the clear kind.** Apple [recommends the regular variant](https://developer.apple.com/design/human-interface-guidelines/materials), which blurs and dims what is behind it, for panels with a lot of text, and says [never to stack glass on glass](https://developer.apple.com/videos/play/wwdc2025/219/). Your HUD already follows the second rule, with one glass panel and plain fills for its controls.

**The weak spot is small, pale text over bright areas.** I calculated contrast from your theme colours and the game's own pictures; the usual minimum is 4.5 to 1. Over the default blue background every theme passes, at 6 to 1 or better. But the panel usually sits under the big cookie, where the milk rises, and over the bright top of plain milk the small text in the four darker themes drops to between 3 and 4.5 to 1. Apple's own version has the same problem: one writer [measured Safari text at under 2 to 1](https://medienbaecker.com/articles/the-web-behind-glass), without saying how.

**Fix it twice.** Today, raise the default Tint slider from 40% to about 60%, which covers plain milk, or pick Frost, which passed over both the darkest and the brightest of the game's backgrounds. Later, raise the tint only where the picture is bright, as Apple's regular glass does, and ease it over about half a second so falling cookies don't make it flicker.

**Draw the HUD inside the page first.** One version then works on Steam and the web, on every system, with no screen recording permission and no always-on-top tricks. Use the best look available: a small lens that bends the game's own background picture (WebGL, untested here), then plain blur and tint, which [every current browser](https://github.com/mdn/browser-compat-data/blob/main/css/properties/backdrop-filter.json) and Steam's old engine support, then a solid panel. The popular shortcut for bending the background [works only in Chromium-based browsers](https://kube.io/blog/liquid-glass-css-svg/). A HUD in the page disappears with the window, so the Python app should carry alerts and a small status while the game is hidden. Keep today's desktop HUD as a Linux extra; separate Windows and Mac windows can wait.

Give the HUD its own switches for less transparency, more contrast and less motion, because Steam's engine is [too old to report the first two](https://github.com/mdn/browser-compat-data/blob/main/css/at-rules/media.json). I found no measurement of what blur costs over this game, so compare its speed with the HUD on and off.

## What was tested, what is a model and what is unknown

| How it is known | What it covers | How far to trust it |
|---|---|---|
| **Read in code** | Click limit, odds, lumps, saving, achievements and hidden-window rules. Steam 2.053 is your installed copy; web 2.058 is an archived copy from 23 December 2026 | Firm for those two builds. I rechecked the key lines for this report |
| **Calculated twice** | Stock market rule, bunched clicks, drop odds, HUD contrast | The sums agree, but they are still models |
| **Calculated once** | Hours to the first ascension, when to double, grandma stages | Trust the ranking, not the numbers |
| **Said by players** | What people want, praise and regret | Approximate counts. Most posts are from 2021 and 2022 |
| **Run as code** | A [start-up pattern][webnote] for both versions and [19 ready-made hints][late], both against stand-ins | Shows the logic works, not that the game accepts it |
| **Not verified** | Reddit, which blocks automated reading. Workshop comments. Mods under Proton, which runs the Windows game on Linux. The Mac build. Safari in the background. The live website, which refused an automated visit | Unknown |

**Run four checks before building far.** Switch on the game's own "Sample Mod" under Options > Manage mods and restart. It should say "Example mod loaded!"; if it doesn't, the Steam half of this plan won't work on your PC. Next, leave the game on another workspace for ten minutes and compare the cookies made with your income. Then enter and leave cheat mode and confirm that nothing new reached Steam. Finally, try ten minutes in a background Safari tab before telling Mac players it works.

## Conclusion

Surviving a minimised window and keeping the game fair turned out to call for the same design. Code inside the page can be limited to what you could see yourself, can offer you the first click, and does not care which window is in front.

That suggests a build order: the in-page core with its own click counter, then fair help, then autopilot, then the cheat copy, and the glass last. Plan for one change nobody here controls. If Steam's version ever moves to a newer engine, it will pick up the once-a-minute rule and lose the exemption that a live connection gives it today, so build in the background timer from the first day.

[src]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/src/main.js>
[gri]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/src/minigameGrimoire.js>
[gar]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/src/minigameGarden.js>
[mkt]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/src/minigameMarket.js>
[steam]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/steam/steam.js>
[readme]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/mods/ReadMe.txt>
[web]: https://web.archive.org/web/20261223103643/https://orteil.dashnet.org/cookieclicker/main.js?v=13h
[settings]: <../src/cookie_clicker_automation_v1/settings.py>
[window]: <../src/cookie_clicker_automation_v1/window.py>
[want]: <../research_notes/Cookie Clicker polish and late game/what_players_want.md>
[late]: <../research_notes/Cookie Clicker polish and late game/late_game.md>
[hidden]: <../research_notes/Cookie Clicker polish and late game/hidden_windows.md>
[webnote]: <../research_notes/Cookie Clicker polish and late game/web_version.md>
[first]: <../research_notes/Cookie Clicker bots and hacks/progression_strategy.md>
