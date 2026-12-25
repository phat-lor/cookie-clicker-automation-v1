# Automate the clicking, keep the choices

**Keep building your own Python bot, and borrow ideas from existing projects instead of installing one on top of it.** Your bot already clicks from outside the game and reads the save file without changing it. That avoids the main side effect of mods, which hold back Steam achievements while they are on. Let it handle clicking, golden cookies, reindeer, Santa and routine purchases at about 8 clicks a second, and leave ascension, the Grandmapocalypse and the minigames to you. If you would rather install something finished, choose [AFK Baker](https://github.com/Reaver1732/afk-baker), but change three defaults first, because out of the box it clicks 30 times a second and can start the Grandmapocalypse for you. Avoid Frozen Cookies-style full autoplay, the debug commands and anything called a "mod menu". Nothing here was run in your game: these findings come from reading project pages, their code and the game's own files on 25 December 2026.

## Two projects are worth your time

The serious projects are JavaScript mods that run inside the game. The Python screen-clicking bots found on GitHub are mostly abandoned, Windows-only or browser-only, and going by their descriptions your project already does more.

| Project | Use it for | Watch out for |
|---|---|---|
| [AFK Baker](https://github.com/Reaver1732/afk-baker) | The best one to install as it is. MIT licence, lists game version 2.053, and does not use hidden game information | One author, 0 stars, about 7,300 lines. Its page does not mention Proton |
| [d1sold/CookieClicker-BOT](https://github.com/d1sold/CookieClicker-BOT) | The best one to learn from. Python on Linux with Steam and Proton, MIT licence | Lists version 2.052. [Predicts spell results by default](https://github.com/d1sold/CookieClicker-BOT/blob/main/main.js), and its installer patches a game file |
| [Cookie Monster](https://github.com/CookieMonsterTeam/CookieMonster) | Advice only: it shows the best purchase and leaves the playing to you | [One report of heavy lag on Steam](https://github.com/CookieMonsterTeam/CookieMonster/issues/1254), now closed |

**If you install AFK Baker**, set clicks to 8 a second, turn off "Include wrath cookies", and set "Stop the grandmapocalypse at" to "Never start". Its [source](https://github.com/Reaver1732/afk-baker/blob/main/afk-baker/main.js) has research buying and wrath cookies on by default, with no limit on the Grandmapocalypse. Pause your own bot while it runs, because two bots compete for the same clicks and purchases.

**From d1sold, borrow the structure only if you outgrow reading the screen.** A small mod sends the game's state to a local Python program [every half second](https://github.com/d1sold/CookieClicker-BOT/blob/main/README.en.md). That gives live numbers and works while the window is covered, whereas the save file your bot reads is only refreshed [about once a minute][src] (main.js:16621). The price is running code inside the game and dealing with the achievement block described below.

## Automate reflexes and routine shopping

**Click speed is the main balance setting.** The game accepts up to [50 clicks a second][src] (main.js:4770). In a [rough simulation made for this research][strategy], the first ascension took about 56 hours at 8 clicks a second and 22 hours at 50. Those figures could be off by half either way, but the gap shows why speed matters. Your default of 10 is reasonable; 8 is gentler, and 15 is a sensible ceiling.

**Golden cookies are the best thing to automate.** They stay for only [13 seconds at first][src] (main.js:5367) and reindeer for [4 seconds][src] (main.js:5762), so a bot removes the need to stare at the screen. Leave red wrath cookies alone, as your bot does by default.

**Christmas is the urgent part.** The season runs [until 31 December][src] (main.js:1302). Buy "A festive hat" for 25 cookies now, because the Santa tab [stays available once you own it][src] (main.js:14698). Bringing Christmas back later needs an upgrade that costs [1,111 heavenly chips][src] (main.js:10330).

**For purchases, pick the lowest payback time**: the time until you can afford an item plus the time it takes to earn its price back. AFK Baker [uses this rule](https://github.com/Reaver1732/afk-baker), and your bot already does too. Start with buying set to "ask", which keeps the decision fun, and switch to "auto" when you walk away.

**A cookie reserve can wait.** A full "Lucky!" reward needs [6,000 seconds of income in the bank][src] (main.js:5536), or 100 minutes. Holding that back only pays off once your best purchase takes roughly two hours to earn itself back, or less after the golden cookie upgrades ([calculation][strategy]). Your bot's "Always keep" slider covers this: it goes up to 120 minutes.

## Leave the big decisions to the player

These choices are the game, so the bot should suggest them and never make them. This split is a judgement, not something anyone has measured.

| Decision | What the bot can do |
|---|---|
| When to ascend, and which heavenly upgrades to buy | Notify you. The [community wiki](https://cookieclicker.wiki.gg/wiki/Ascension_guide) suggests a first ascension at 365 prestige; other players suggest anywhere from 100 to 440 |
| Starting the Grandmapocalypse | Never buy "One mind", the [research upgrade that begins it][src] (main.js:10066). Your bot already blocks it |
| Spending sugar lumps, dragon auras, seasons | Remind you |
| Garden, Pantheon, Grimoire, stock market | Nothing |
| Kittens, golden cookie upgrades, the first of each new building | Offer an "ask me first" option, even in automatic mode |

If waits still feel too long, a mod that runs the game at 1.5 times speed is the mildest shortcut found. It shortens waiting without skipping any decision. A [sample is in the notes][hacks], but it was only tested against a stand-in, not the real game.

## Avoid shortcuts that finish the game

**Never use the built-in cheats.** `Game.RuinTheFun()` [unlocks nearly everything at once][src] (main.js:15888), and `Game.OpenSesame()` opens a debug panel with similar powers. Skip save editing and changing the system clock as well. In other bots, keep these off: more than 15 clicks a second, spell prediction, hidden stock trends, automatic combos and automatic ascension.

**Some downloads are a poor idea regardless of balance.** The Steam version of Frozen Cookies [downloads its code over an unencrypted connection](https://github.com/erbkaiser/FrozenCookies/blob/main/Steam/FrozenCookies/main.js) each time the game starts. [gtglkv](https://github.com/Forcechelocate/gtglkv) and [dytboi](https://github.com/LeopardDetonate/dytboi) appeared this week under random names, with descriptions matching other projects and links to the same unnamed server. Do not download either one. I did not inspect their code. ["Lapide Menu"](https://github.com/nonumbershere/Lapide-Menu-Steam-Cookie-Clicker-Client) calls itself a cheat menu injector.

**Mods hold back Steam achievements unless their author opts out of the block**, according to the [guide that ships with the game][readme]. AFK Baker [opts out](https://github.com/Reaver1732/afk-baker/blob/main/afk-baker/info.txt), so achievements keep working. d1sold's bot [does not](https://github.com/d1sold/CookieClicker-BOT/blob/main/info.txt), although its page says achievements count. The block is a delay: the game sends earned achievements [the next time it loads without a blocking mod][steam] (steam.js:124). Restoring a save does not take Steam achievements back.

**Before trying any mod, use Options > Export save** and keep the text outside the game folder. Copying the save file by hand is less reliable, because the game may [prefer its Steam Cloud copy][steam] (steam.js:98).

## What was not tested or confirmed

- **No bot, mod or cheat was run in your game.** Descriptions come from authors' pages and from reading code. AFK Baker's code was searched, not fully audited.
- **Mods under Proton are likely to work but unconfirmed here.** d1sold documents that setup; AFK Baker does not. To check, enable the "Sample Mod" that ships with the game.
- **The hours and reserve timings are estimates.** The simulation left out Santa, reindeer, wrinklers, sugar lumps and minigames.
- **Several sources could not be opened**, including Steam Workshop pages and the main Steam ascension guide. Reddit was not searched, so player opinion is thin.
- **No ban risk was found, but no official Valve rule was read.** The [store page](https://store.steampowered.com/app/1454400/Cookie_Clicker/) lists the game as single-player and shows no anti-cheat.

## Conclusion

You do not need a hack to escape the grind. Catching every golden cookie and clicking at a human pace already removes most of it, using rewards the game gives everyone. What decides whether it stays fun is how much the bot chooses for you, so the "ask" mode matters more than any extra automation.

Two small additions would still help: "ask me first" for milestone purchases while buying is automatic, and a notification when a first ascension makes sense.

[src]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/src/main.js>
[steam]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/steam/steam.js>
[readme]: <~/.local/share/Steam/steamapps/common/Cookie Clicker/resources/app/mods/ReadMe.txt>
[strategy]: <../research_notes/Cookie Clicker bots and hacks/progression_strategy.md>
[hacks]: <../research_notes/Cookie Clicker bots and hacks/hacks_and_modding.md>
