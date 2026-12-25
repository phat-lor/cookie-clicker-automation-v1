<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/readme/browser-hero-dark.webp">
  <img src="../docs/readme/browser-hero-light.webp" alt="One paste. It plays itself. A glass browser window with a console prompt floats above a giant cookie at sunrise." width="100%">
</picture>

# Cookie Clicker Automation v1, the browser edition

[![Plays on the web and on Steam](https://img.shields.io/badge/plays%20on-the%20web%20and%20Steam-C98A4B)](#start)
[![One file](https://img.shields.io/badge/install-one%20paste-1D1D1F)](#start)
[![Plain JavaScript](https://img.shields.io/badge/plain-JavaScript-F7DF1E)](companion.js)

The whole suite as one script that lives inside the game's page: the same clicking, catching and buying, the same autopilot and blatant mode, and its own liquid glass panel. No Python, no account, no extension needed. Nothing is sent anywhere, and all it loads are the game's own pictures from the game's own server.

> **Read a script before you paste it into a console.** Whatever you paste can do anything on that page. This one is plain, commented text for that reason. If a stranger tells you to paste something you can't read, don't.

## Start

**Export your save first:** in the game, Options, then Export save. Keep the text somewhere safe.

### Try it with one paste

1. Open [Cookie Clicker](https://orteil.dashnet.org/cookieclicker/) and press F12, or Cmd+Option+J in Chrome on a Mac. Choose **Console**.
2. Copy all of [`console.js`](console.js), paste it and press Enter. Chrome and Firefox first ask you to type `allow pasting`.

It is gone after a reload. In Chrome and Edge you can keep it as a snippet: Sources, Snippets, New snippet, paste, then Ctrl+Enter each time. Pasting it again replaces the copy that is running. In Safari, first switch on "Show features for web developers" in its Advanced settings, then press Cmd+Option+C.

### Keep it for good

1. Install Tampermonkey or Violentmonkey in your browser. In Chrome 138 and newer, also switch on "Allow User Scripts" for it on the extensions page.
2. Make a new script, replace everything in it with [`cookie-clicker-automation-v1.user.js`](cookie-clicker-automation-v1.user.js) and save.

It starts by itself on every visit, and only on the game's two official addresses. It has no update address, so you put in a newer version yourself.

### On Steam, without Python

1. In the game open Options, Manage mods, and press "Open /mods folder".
2. Copy the folder [`steam-mod`](steam-mod) into the folder `local` you see there, then restart the game.

Use either this or [the Python version](../README.md), not both. If both are there, this one steps aside.

## The panel

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/readme/browser-panel-dark.webp">
  <img src="../docs/readme/browser-panel-light.webp" alt="Three pages of the browser edition's own glass panel above the cookie: Suite with a search for garden, Play with its dial, and Insight with timers and goals." width="100%">
</picture>

| Key | What it does |
|---|---|
| Shift+P | Start or pause |
| Shift+H | Hide or show the panel |
| Shift+X | Stop everything at once: clicking, buying, autopilot and blatant mode |

Change or remove the keys in Settings, Keys. The bent glass edge needs Chrome, Edge or another Chromium browser; others get a plain blur. "Solid" in Settings, Look, is the easiest to read and the lightest on the computer.

## What it does

- **Fair, on from the start.** Clicks the big cookie 1 to 45 times a second, catches golden cookies, reindeer and fortunes, harvests ripe sugar lumps, opens Santa's presents, and buys with cookies you have. It earns cookies only by playing and never edits your save. Wrath cookies are left alone until you switch them on.
- **Buying with foresight.** It picks what pays for itself soonest, golden cookies counted in, and thinks ahead to the next upgrade that a building opens. Once it pays better than spending, it first fills the bank for full "Lucky!" cookies, and says so.
- **Autopilot, off.** Research, seasons, ascending, sugar lumps, the dragon and all four minigames stay yours until you switch it on, one switch for each.
- **Blatant, off.** Open cheating, usually **on a copy**: switch it off and your real game comes back as if you had just loaded it. **For real** uses your own save, asks first and stores a restore point. It always starts off, also after a reload.
- **Insight, session and restore points.** Goals, timers, odds, what you made, and a way back.

"Give me the first go" in Settings leaves golden cookies to you until their last four seconds. More than 15 clicks a second gets you the achievement "Uncanny clicker", as it would by hand.

## Good to know

- **Saving while on a copy:** "Export save" in the game's options gives you the copy then. For your real save use "Show my save as text" under Restore points.
- **In the background** it keeps playing at the normal speed, never faster. In Safari it probably does too, but that hasn't been tested, and Safari may stop a hidden tab altogether.
- **Alerts** can call you for golden cookies or big combos. Your browser asks for permission when you switch one on.
- **Settings** are kept in this browser only. "Copy or paste" in Settings moves them to another one.
- **For the curious:** in the console, `CookieClickerAutomation` offers `start()`, `pause()`, `show()`, `hide()`, `set('rate', 20)`, `advice()`, `status()`, `catalogue()`, `act(id)` and `blatant(true)`.

## Stop it, or remove everything

- The square button in the panel stops everything at once.
- "Stop and remove" in Settings, or `CookieClickerAutomation.stop()` in the console, takes it out of the page. A userscript starts again with the next visit, until you switch it off in Tampermonkey or Violentmonkey.
- `CookieClickerAutomation.forget()` also deletes its settings. Your restore points stay, and so do the times of cheating, which tell a cheated save from a fair one.
- To remove those too, take the script, snippet or `steam-mod` folder away. If you still need a restore point, go back to it first. Then paste this into the console on the game's page:

  ```js
  Object.keys(localStorage).filter(key => key.startsWith('cookie clicker automation v1')).forEach(key => localStorage.removeItem(key))
  ```

Your game stays as it is.

## Changing it

Everything is made from [`companion.js`](companion.js) and the feature files it shares with the Python version, in `src/cookie_clicker_automation_v1/mod/`. After a change:

```sh
python browser/build.py
uv run pytest tests/test_browser.py
```

## License

Apache-2.0, like [the whole project](../README.md#license). An unofficial fan project, not affiliated with Orteil, DashNet or Playsaurus.

Made with ♥ by [Pat](https://patna.win) and Claude.
