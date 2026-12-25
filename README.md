<picture>
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="docs/readme/1-hero-dark.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/1-hero-light.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/1-hero-loop.webp">
  <img src="docs/readme/1-hero-loop-light.webp" alt="Cookie Clicker. On autopilot. A liquid glass control panel floats above a giant cookie at sunrise." width="100%">
</picture>

# Cookie Clicker Automation v1

[![Cookie Clicker 2.053](https://img.shields.io/badge/Cookie%20Clicker-2.053-C98A4B)](https://store.steampowered.com/app/1454400/Cookie_Clicker/)
[![Steam and browser](https://img.shields.io/badge/plays%20on-Steam%20and%20browser-1b2838)](#start)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB)](https://www.python.org)
[![Made with uv](https://img.shields.io/badge/made%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

Cookie Clicker is wonderful until your finger gives up. This takes the grind off your hands: it clicks, catches golden cookies and reindeer, and buys what pays off first, while the decisions that make the game stay yours. It plays in the game on Steam or in your browser, even while the window is minimized, and you steer it from a liquid glass panel.

Want more help? One switch at a time it also tends your garden, trades stocks and ascends for you. Want chaos? Blatant mode cheats openly, on a copy of your save, and your real game stays untouched.

## Start

**On Steam**

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), a small free program that fetches everything else by itself. You don't need to know any Python.
2. In the folder `launchers`, double-click the starter for your system. The first time takes a few minutes.
3. Press **Set up** in the panel that appears, then restart Cookie Clicker once.

Next time only step 2 is needed. If a window with text opens as well, leave it open: closing it stops everything. Can't see the panel? Start it once more and it comes back to its usual place.

From a terminal, one line does the same as the starter:

```sh
uv run cookie-clicker-automation-v1
```

**In your browser**

Copy all of [`browser/console.js`](browser/console.js), press F12 on the [Cookie Clicker page](https://orteil.dashnet.org/cookieclicker/), paste it into the console and press Enter. No Python needed. To have it start by itself, see [the browser edition](browser/README.md).

## Three levels, one switch each

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/2-levels-dark.webp">
  <img src="docs/readme/2-levels-light.webp" alt="Three glass blocks with a cookie inside: Fair is calm, Autopilot is circled by rings of light, Blatant bursts open." width="100%">
</picture>

| Level | What it does | Starts |
|---|---|---|
| **Fair** | Clicks, catches golden cookies, reindeer and fortunes, and buys with cookies you earned. Steam achievements stay honest. | On |
| **Autopilot** | Makes the big choices too: garden, stock market, spells, spirits, seasons, dragon, sugar lumps, ascending. 49 settings, only moves you could make yourself. | Off, one switch each |
| **Blatant** | Open cheating: speed, free cookies, endless effects, every unlock. 93 ways to break the game. | Off, and on a **copy** of your save |

## Meet the panel

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/3-panel-dark.webp">
  <img src="docs/readme/3-panel-light.webp" alt="Three pages of the glass panel above the cookie: Suite with its switches, Play with its dial and the next purchase, and Insight with timers and goals." width="100%">
</picture>

Real liquid glass, in five themes and any size, and readable over the busiest bakery. On Hyprland and in Chromium browsers it bends the game behind it. Elsewhere it is a calm sheet of frosted glass.

- **Play:** turn the cookie to set the pace, press it to start or pause. **Cozy** clicks 5 times a second and asks before buying, **Balanced** clicks 10 times and buys for you, **Fast** clicks 40 times and buys too.
- **Suite:** every autopilot and blatant feature, with search, presets and one plain sentence about each.
- **Insight:** timers, goals and what's left to find. Only things you could work out yourself.
- **Session:** what you made, how fast, and what happened.
- **Settings:** clicking, buying, alerts and the look of the glass.

**Stop** is on every page. It pauses everything and leaves blatant mode. Drag the panel anywhere, or shrink it to a small bar.

Eight seconds of it at work:

<picture>
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="docs/readme/3-panel-still-dark.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/3-panel-still-light.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/3-panel-loop.webp">
  <img src="docs/readme/3-panel-loop-light.webp" alt="The panel in use: the dial turns up from 10 to 30 clicks a second, a golden cookie is caught, a switch goes on in the Suite, Insight shows its timers, and a temple is bought." width="100%">
</picture>

## What it can do

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/6-features-dark.webp">
  <img src="docs/readme/6-features-light.webp" alt="45 clicks a second, golden cookies and reindeer, playing in the background, garden, stocks and spells, restore points." width="100%">
</picture>

<table>
<tr>
<td width="96" align="center" valign="middle"><img src="docs/readme/icon-clicking.webp" alt="" width="72"></td>
<td valign="middle"><b>Clicks for you</b><br>1 to 45 clicks a second, at the pace you set on the dial. It goes on while you use your mouse for something else.</td>
<td width="96" align="center" valign="middle"><img src="docs/readme/icon-golden.webp" alt="" width="72"></td>
<td valign="middle"><b>Catches what shines</b><br>Golden cookies, reindeer and fortunes, the moment they appear. Or take the first go yourself, and it only saves what you would miss.</td>
</tr>
<tr>
<td width="96" align="center" valign="middle"><img src="docs/readme/icon-buying.webp" alt="" width="72"></td>
<td valign="middle"><b>Buys with foresight</b><br>What earns its price back soonest, and the next upgrade a building opens. It can ask you first, or keep a reserve.</td>
<td width="96" align="center" valign="middle"><img src="docs/readme/icon-background.webp" alt="" width="72"></td>
<td valign="middle"><b>Plays on, unseen</b><br>Minimized, covered, on another workspace: the game keeps its full speed, and it goes on catching and buying.</td>
</tr>
<tr>
<td width="96" align="center" valign="middle"><img src="docs/readme/icon-garden.webp" alt="" width="72"></td>
<td valign="middle"><b>Looks after everything</b><br>Garden, stock market, spells and spirits, seasons, dragon and sugar lumps. One switch each, so you hand over only what bores you.</td>
<td width="96" align="center" valign="middle"><img src="docs/readme/icon-insight.webp" alt="" width="72"></td>
<td valign="middle"><b>Knows what comes next</b><br>When the next golden cookie can come, what your bank is worth in a Lucky, how close the next level is, and what is left to find.</td>
</tr>
<tr>
<td width="96" align="center" valign="middle"><img src="docs/readme/icon-blatant.webp" alt="" width="72"></td>
<td valign="middle"><b>Breaks the game, if you ask</b><br>100 times the speed, cookies out of nowhere, every upgrade at once. On a copy, so it never costs you your real game.</td>
<td width="96" align="center" valign="middle"><img src="docs/readme/icon-restore.webp" alt="" width="72"></td>
<td valign="middle"><b>Always has a way back</b><br>It stores a restore point before anything big, and whenever you like. One press brings that game back.</td>
</tr>
</table>

<details>
<summary><b>Where do I find it?</b></summary>

| You want | Where |
|---|---|
| Never to click again | On from the start, 1 to 45 clicks a second |
| Golden cookies, reindeer and fortunes caught | On from the start |
| The best next purchase, worked out for you | On from the start, or "Ask me" first |
| The first go at golden cookies yourself | Settings, "Give me the first go" |
| A garden that finds new seeds by itself | Autopilot, "Tend the garden" |
| Profit on the stock market | Autopilot, "Trade stocks" |
| Spells at the right moment | Autopilot, "Cast spells" |
| The cookies and upgrades of every season | Autopilot, "Work through the seasons" |
| A dragon that is trained, petted and well dressed | Autopilot, group "Dragon" |
| 1,000 ascensions | Autopilot, "Ascend over and over" |
| The whole game played for you | Presets "Full autopilot" and "Run all minigames" |
| To practise huge combos | Blatant, "Combo practice" |
| Everything 100 times as fast | Blatant, "Game speed" |
| To see what the next ten Hands of Fate bring | Blatant, "Show the next ten fates" |
| A way back from anything | Suite, "Restore points" |

</details>

## Cheat without the regret

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/5-copy-dark.webp">
  <img src="docs/readme/5-copy-light.webp" alt="Left, your real game: a cookie resting on a plinth. Right, the copy: the same cookie under a glass dome with a golden storm raging inside." width="100%">
</picture>

Blatant mode plays on a copy. Go wild, then press **Back to my real game**, or just close the game: your real game is back, as if you had just started it. Blatant mode always starts off, and nothing you win on a copy reaches Steam.

**Play for real** uses your own save instead. It asks every time, stores a restore point first, and tells you what it means for your Steam achievements. Steam can't take achievements back, so it gets none from cheating unless you allow it.

There is room for eight restore points in the game's own storage, and your own stay the longest. For a backup that lasts, use Options, Export save, while you are in your real game. On a copy it would export the copy.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/4-how-it-works-dark.webp">
  <img src="docs/readme/4-how-it-works-light.webp" alt="The panel, the bot and the in-game part, joined by light: you steer, it decides, it plays." width="100%">
</picture>

- **The in-game part** is a small mod in the game's own folder for mods. It clicks, catches and buys inside the game, so it doesn't matter whether you can see the window.
- **The bot** is a Python program beside the game. It reads the game four times a second and decides what is worth doing.
- **The panel** shows what is going on and passes on what you want.

They talk to each other only on your own computer, and the bot and the in-game part prove to each other who they are first. On Linux it also plays without the in-game part, by looking at the window: then only the fair level is there and the window has to be in view.

## Good to know

- **45 clicks a second is the honest top speed.** The game ignores clicks less than 20 ms apart. Above 15 you get the achievement "Uncanny clicker", as you would by hand.
- **It buys with foresight.** It picks what earns its price back soonest, thinks ahead to the next upgrade a building opens, and saves up for full "Lucky!" rewards once that pays.
- **It leaves the big decisions to you** until you switch on the autopilot for them: research and the Grandmapocalypse, seasons, the dragon, spending sugar lumps, ascending.
- **It protects what a click could ruin.** It won't click while your Shimmering veil is on, or in a "Born again" run that could still earn Neverclick.
- **Full autopilot is fast.** The game goes by in days. Use it to watch rather than to play.

## Commands

```sh
uv run cookie-clicker-automation-v1             # start; add --no-hud for the terminal only
uv run cookie-clicker-automation-v1 toggle      # start or pause; also: start, pause, quit
uv run cookie-clicker-automation-v1 panic       # leave blatant mode at once
uv run cookie-clicker-automation-v1 install     # set up the in-game part; uninstall removes it
```

They make handy keyboard shortcuts. `--rate 8`, `--paused` and `--seconds 600` apply to one run.

## Privacy and safety

- **Nothing is sent anywhere.** No account, no telemetry, no server of ours. Only `uv` goes online, to fetch the packages it needs at the first start.
- **Your save is changed only by the game itself.** The bot reads it and never writes it.
- **Your settings** are in `~/.config/cookie-clicker-automation-v1/` on Linux, `%APPDATA%` on Windows and `~/Library/Application Support/` on Mac.
- **To remove everything:** run `uninstall`, then delete that folder and this one. Restore points stay in the game's own storage.

## If something doesn't work

- **"Not connected":** restart the game once after setting up. If it still doesn't connect, look under Options, Manage mods, whether "Cookie Clicker Automation v1" is switched on.
- **Linux opens the starter as a text:** open a terminal in this folder and type `"launchers/Start on Linux.sh"`.
- **After an update** of this program the panel offers "Update the in-game part". Restart the game once after that.
- **The game sleeps:** if "Sleep mode timeout" is on in the game's options, press "Click here" in it to wake it.
- **No panel:** it needs Quickshell (Hyprland and similar) or PySide6. On other Linux desktops: `uv sync --extra window-hud`.

It is built and tested on Linux, with the game's own code in version 2.053. The Windows side has only been tested with Windows' Python under Proton, and nobody has tried it on a Mac yet.

## For tinkerers

```sh
uv sync
uv run pytest                    # over 1,200 tests, many on the installed game's own code
python browser/build.py          # builds the browser edition from the same feature files
```

| Where | What |
|---|---|
| `src/.../bot.py` | The brain: one thread clicks, one looks after everything else |
| `src/.../mod/` | The in-game part, one file per feature group, and `inside.py`, which talks to it |
| `src/.../suite.py`, `coach.py` | Autopilot, blatant mode, insight, hints and big buys |
| `src/.../buyer.py`, `strategy.py`, `state.py` | What to buy next, worked out from the save |
| `src/.../screen.py`, `vision.py`, `window.py` | Playing by looking at the window, on Linux |
| `src/.../hud/`, `link.py` | The panel and its connection |
| `browser/` | The browser edition, built from the same feature files |
| `docs/art/` | The Blender scenes behind the pictures on this page |
| `tools/benchmark/` | Measures how fast the buying rule gets anywhere |
| `reports/` | Research on other bots, strategy, hidden windows and the glass look |

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE): if you use or redistribute this, keep the credit to Pat ([patna.win](https://patna.win)).

An unofficial fan project, not affiliated with Orteil, DashNet or Playsaurus. Cookie Clicker and its art are theirs, and the game is well worth [buying on Steam](https://store.steampowered.com/app/1454400/Cookie_Clicker/).

Made with ♥ by [Pat](https://patna.win) and Claude.
