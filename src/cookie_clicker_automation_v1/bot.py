"""The bot. One thread clicks the big cookie, another looks after everything else.

It plays through the mod inside the game when that is connected, and otherwise, on Linux,
by looking at the game's window.
"""

import math
import re
import threading
import time
import traceback
from collections import Counter, deque
from pathlib import Path

from .art import find_art, find_save
from .buyer import Buyer
from .coach import Session, reminder
from .folders import config_folder
from .hud import game_on_screen
from .inside import InsideGame
from .install import install, is_current, is_installed
from .log import log
from .numbers import short
from .screen import ScreenPlayer, can_see
from .state import mod_is_off
from .suite import OFF, Suite

HEARTBEAT = 1 / 15  # seconds; lets the mod act on time while the hidden game's own timers are slow
MOD_NAME = "cookie clicker automation v1"
CALM = 600  # seconds without a new hint after the player dismissed one
SILENCE = 5  # seconds without news after which the game counts as asleep
LAST_SECONDS = 4  # when the player gets the first go at golden cookies
BIG_BOOST = 100  # effects multiplied together; a Frenzy alone is 7
HANDLED = {  # by the autopilot, so there is nothing to decide about these hints any more
    "auto_ascend": ["ascend", "leftovers"], "auto_research": ["one-mind"], "auto_lumps": ["lumps"], "auto_dragon": ["dragon"],
    "auto_seasons": ["season"], "auto_wrinklers": ["first-wrinkler"], "auto_slots": ["slot"],
}
WELCOME = {"id": "welcome", "text": "Hello! Turn the cookie to set the pace, press it to pause. Drag this panel by any empty spot."}
SETTING_FOR = {"golden cookie": "golden", "reindeer": "reindeer", "wrath cookie": "wrath"}


def tidy(value):
    """The same, without numbers that have no end, which the panel could not read."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: tidy(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [tidy(item) for item in value]
    return value


class Bot:
    def __init__(self, settings, art=None):
        self.settings = settings
        self.art = art or find_art()
        self.stop = threading.Event()
        self.running = not settings.start_paused
        self.click_lock = threading.Lock()
        self.inside = InsideGame(self.hear, on_leave=self.game_left)
        self.suite = Suite(settings, self.inside)
        self.screen = ScreenPlayer(self) if can_see() else None
        self.buyer = Buyer(settings, self.art)
        self.bank = None  # cookies in the bank
        self.bank_time = 0.0  # when that last changed
        self.income = 0.0  # cookies a second, clicks included
        self.on_screen = None  # whether the game's workspace is showing
        self.counts = Counter()
        self.recent = deque(maxlen=200)  # (time, clicks) for the latest big cookie clicks
        self.pace = None  # (connection number, rate) the mod was last told
        self.made = 0  # clicks the mod had made when it last reported
        self.events = deque(maxlen=20)
        self.event_number = 0
        self.session = Session()
        self.tracked = None  # the state the session last counted
        self.calm_until = 0.0  # no new hint before this, after one was dismissed
        self.quiet_until = 0.0  # just after a jump to another save, when old numbers may still arrive
        self.holding = False  # waiting because the player is using the mouse in the game
        self.told = set()  # problems the player has heard about
        self.warned = False  # about an in-game part that can't prove it is ours
        self.alerted = set()  # what the player has been called for and is still going on
        self.dismissed_file = config_folder() / "dismissed-reminders.txt"
        self.dismissed = set(self.dismissed_file.read_text(encoding="utf-8").split("\n")) if self.dismissed_file.exists() else set()
        self.cant_set_up = ""  # why, if the last try failed
        self.facts, self.known, self.failed = self.list_facts(), {}, set()
        self.check_installed()
        self.pass_on(settings.problem)

    # What the HUD sees

    def status(self):
        """Everything the panel shows. If one part can't be worked out, it keeps its last value."""
        news, failed = {}, set()
        for name, find in self.facts.items():
            try:
                news[name] = tidy(find())
            except Exception as problem:  # noqa: BLE001 - one odd number must not cost the player the panel
                news[name] = self.known.get(name)
                failed.add(name)
                if name in self.failed:  # a single time can be the other threads changing something half-way
                    self.trouble(problem)
        self.known, self.failed = news, failed
        return news

    def list_facts(self):
        return {
            "state": lambda: self.describe(),
            "running": lambda: self.running,
            "help": lambda: self.help(),
            "inside": lambda: self.inside.connected,
            "hidden": lambda: bool(self.inside.latest.get("hidden")),
            "installed": lambda: self.installed,
            "outdated": lambda: self.outdated,
            "rate": lambda: self.click_rate(),
            "bank": lambda: self.bank,
            "bank_text": lambda: None if self.bank is None else short(self.bank),
            "cps_text": lambda: self.income_text(),
            "counts": lambda: dict(self.counts),
            "events": lambda: list(self.events)[-6:],
            "next": lambda: self.buyer.summary(self.bank),
            "reminder": lambda: self.reminder(),
            "insight": lambda: self.suite.cards,
            "suite": lambda: self.suite.status(),
            "on_screen": lambda: self.on_screen,
            "settings": lambda: self.settings.as_dict(),
            "session": self.describe_session,
            "area": lambda: self.screen and self.screen.area,
            "cookie": self.describe_cookie,
        }

    def describe_cookie(self):
        """Where the big cookie is in the window, and its radius."""
        spot = self.screen and self.screen.cookie
        return [*spot, self.screen.radius] if spot else None

    def describe_session(self):
        session = self.session
        return {
            "seconds": round(session.seconds),
            "earned_text": short(session.earned),
            "per_hour_text": short(session.per_hour),
            "history": session.history,
        }

    def catalogue(self):
        """The suite's features, with a number that changes when they do."""
        return self.suite.catalogue_number, {"catalogue": self.suite.catalogue}

    def describe(self):
        if not self.running:
            return "paused"
        if self.inside.connected:
            if self.inside.latest.get("asleep") or time.monotonic() - self.inside.heard_at > SILENCE:
                return "asleep"
            if self.inside.latest.get("ascending"):
                return "ascending"
            if self.settings.big_cookie and self.inside.latest.get("veil"):
                return "veil"
            if self.settings.big_cookie and self.spoils_run():
                return "neverclick"
            return "yielding" if self.holding else "running"
        if self.screen is None or self.screen.area is None:
            return "no window"
        if self.screen.held_back and self.settings.big_cookie:
            return "yielding"
        return "no cookie" if self.settings.big_cookie and self.screen.cookie is None else "running"

    def help(self):
        """What to do when the game can't be reached."""
        if self.inside.refused:
            return "Another program is using this one's connection. Close it, or wait a moment."
        if self.cant_set_up:
            return f"Set-up failed. {self.cant_set_up}."
        if self.installed and mod_is_off(find_save(self.art), MOD_NAME):
            return "The game has the in-game part switched off. Turn it on under Options, Manage mods, then restart the game."
        if self.installed:
            return "Open Cookie Clicker in Steam. If it is open, restart it once."
        if self.screen:
            return "Open Cookie Clicker in Steam."
        return "Set up the in-game part, then restart Cookie Clicker once."

    def income_text(self):
        if self.inside.connected:
            return short(self.inside.latest.get("cps", 0))
        return short(self.buyer.state.cps) if self.buyer.state else None

    def reminder(self):
        """A hint about something only the player should decide."""
        if not self.settings.reminders or self.buyer.state is None or self.suite.cheating or self.bank is None:
            return None
        if time.monotonic() < self.calm_until:
            return None
        ascending = bool(self.inside.latest.get("ascending"))
        handled = [start for item, starts in HANDLED.items() if self.settings.extras.get(item, "off") not in (False, "off") for start in starts]
        found = reminder(self.buyer.state, time.time(), self.dismissed, self.session.lately, ascending, handled)
        return found or (None if WELCOME["id"] in self.dismissed else WELCOME)

    def note(self, kind, text):
        self.event_number += 1
        event, last, now = {"kind": kind, "text": text, "times": 1}, self.events[-1] if self.events else {}, time.monotonic()
        if kind == "bought" == last.get("kind") and now - last["at"] < 5:  # a burst shares one line
            self.events.pop()
            event["times"] = last["times"] + 1
            event["text"] = f"Bought {event['times']} things, last {text.removeprefix('Bought ')}"
        self.events.append(event | {"id": self.event_number, "time": time.strftime("%H:%M"), "at": now})
        log(text)

    def tally(self, kind, text="", amount=1):
        """Count something and put it in the log. What blatant mode brings in doesn't count."""
        if self.suite.cheating:
            return
        self.counts[kind] += amount
        if text:
            self.note(kind, text)

    def caught(self, kind):
        self.tally(kind, f"Caught a {kind}")

    def pass_on(self, problem):
        """Tell the player about a problem, once."""
        if problem and problem not in self.told:
            self.told.add(problem)
            self.note("info", problem)

    def trouble(self, problem):
        """Something failed that should never fail. Playing goes on, and the log says what it was."""
        text = repr(problem)
        if text not in self.told and len(self.told) < 100:  # the same one can come back many times a second
            self.told.add(text)
            where = traceback.extract_tb(problem.__traceback__)[-1:]
            log(text + "".join(f" in {Path(place.filename).name}, line {place.lineno}" for place in where))
        self.pass_on(f"Something went wrong and was skipped ({type(problem).__name__})")

    # What the HUD can ask for

    def handle(self, message):
        """Carry out one message from the HUD or the command line."""
        if isinstance(message.get("set"), dict):
            self.change(message["set"])
        action, name = message.get("do"), message.get("name")
        if action in ("pause", "start", "toggle"):
            self.running = not self.running if action == "toggle" else action == "start"
            self.note("info", "Started" if self.running else "Paused")
        elif action == "reset settings":
            self.settings.reset()
        elif action == "install":
            self.set_up()
        elif action == "dismiss":
            self.dismiss(message.get("id"))
        elif action == "buy":
            self.buyer.approve(name)
        elif action == "skip":
            self.buyer.skip(name)
            self.note("info", f"Skipped {name} for ten minutes")
        elif action == "act":
            self.suite.act(message.get("id"), message.get("value"))
        elif action == "vault":
            if message.get("what") == "restore":
                self.session.add(time.time(), None)
                self.quiet_until = time.time() + 2
            self.suite.vault(message.get("what"), message.get("id"))
        elif action == "quit":
            self.stop.set()

    def change(self, changes):
        if changes.get("blatant") and not self.inside.connected:
            changes = {key: value for key, value in changes.items() if key != "blatant"}
            self.note("info", "Blatant mode needs the in-game part")
        if changes.get("blatant") is False:
            changes = changes | OFF
        self.settings.change(changes)
        self.pass_on(self.settings.problem)

    def check_installed(self):
        app = self.art.parents[1]
        self.installed = is_installed(app)
        self.outdated = self.installed and not is_current(app)

    def set_up(self):
        """Put the mod in place, because the player asked for it."""
        try:
            install(self.art.parents[1])
        except (OSError, SystemExit) as problem:
            why = str(getattr(problem, "strerror", None) or problem)
            self.note("info", f"Set-up failed: {why}")
            self.cant_set_up = re.split(r": (?=/|[A-Z]:)", why)[0]  # without the long path
            return
        self.cant_set_up = ""
        self.check_installed()
        self.note("info", "Set up. Restart Cookie Clicker once")

    def dismiss(self, name):
        if isinstance(name, str) and "\n" not in name:
            self.dismissed.add(name)
            self.calm_until = time.monotonic() + CALM
            self.dismissed_file.parent.mkdir(parents=True, exist_ok=True)
            self.dismissed_file.write_text("\n".join(sorted(self.dismissed)), encoding="utf-8")

    # Playing

    def run(self):
        self.inside.start()
        clicker = threading.Thread(target=self.click_big_cookie, args=(self.open_screen(),), daemon=True)
        clicker.start()
        try:
            self.watch()
        finally:
            self.stop.set()
            clicker.join(timeout=2)
            self.inside.stop()
            log("Stopped. Clicked: " + (", ".join(f"{n} × {k}" for k, n in self.counts.items()) or "nothing"))

    def open_screen(self):
        """The clicker's own connection to the window. Without a screen to talk to, the mod still works."""
        try:
            return self.screen.open() if self.screen else None
        except Exception as problem:  # noqa: BLE001 - whatever is wrong with the screen, the mod can still play
            self.screen = None
            self.trouble(problem)
            return None

    def click_big_cookie(self, window):
        due = time.monotonic()
        while not self.stop.is_set():
            wanted = self.running and self.settings.big_cookie
            try:
                if self.inside.connected:
                    self.holding = self.player_is_playing()
                    self.set_pace(self.settings.rate if wanted and not self.holding and not self.spoils_run() else 0)
                    due = time.monotonic() + HEARTBEAT
                elif wanted and window and self.screen.click_cookie(window):
                    self.count_clicks(1)
                    due = max(due + 1 / self.settings.rate, time.monotonic())
                else:
                    due = time.monotonic() + (0.02 if wanted else 0.1)
            except Exception as problem:  # noqa: BLE001 - one bad click must not end the clicking
                self.trouble(problem)
                due = time.monotonic() + 1
            self.stop.wait(max(0.0, due - time.monotonic()))

    def spoils_run(self):
        """In a "Born again" run a few clicks would cost the player two rare achievements for good.
        So the big cookie is left alone until the player has clicked it a lot, or a million are baked."""
        state = self.inside.state
        return bool(state) and state.ascension_mode == 1 and state.big_cookie_clicks <= 15 and state.total_baked < 1e6

    def player_is_playing(self):
        """Whether to wait, because the player asked for that while they use the mouse in the game."""
        latest = self.inside.latest
        return self.settings.yield_to_mouse and bool(latest.get("held") or latest.get("idle", 99) < self.settings.quiet)

    def set_pace(self, rate):
        """The mod makes the clicks itself, so none are lost when the game stalls for a moment."""
        pace = self.inside.number, rate
        if pace != self.pace and self.inside.order(do="pace", rate=rate):
            self.pace = pace
        self.inside.order(do="tick")

    def count_clicks(self, number):
        self.tally("big cookie", amount=number)
        self.recent.append((time.monotonic(), number))

    def click_rate(self):
        """Clicks a second over the last two seconds."""
        since = time.monotonic() - 2
        return sum(number for moment, number in list(self.recent) if moment > since) / 2

    def watch(self):
        turn, missing = 0, False
        while not self.stop.is_set():
            started = time.monotonic()
            try:
                if turn % 4 == 0:
                    self.on_screen = game_on_screen()
                playing = self.play(turn)
                while playing and self.buyer.eager and time.monotonic() - started < 0.2:
                    # Income comes in bursts, so a full bank is spent faster than one thing a round.
                    self.stop.wait(0.07)
                    if self.inside.connected and not self.stop.is_set():
                        self.shop()
            except Exception as problem:  # noqa: BLE001 - one bad round must not end the bot
                self.trouble(problem)
                playing = True
            if not playing:
                self.inside.start()  # tries again if another program had the port
                if not missing:
                    self.note("info", "Waiting for Cookie Clicker")
                self.bank = None
            turn, missing = turn + 1, not playing
            self.stop.wait(max(0.0, (0.25 if playing else 1) - (time.monotonic() - started)))

    def play(self, turn):
        """One round. Returns False if there is no game to play."""
        if self.inside.connected:
            self.play_inside(turn)
            return True
        self.suite.wait_for_return()
        self.holding = False
        if self.screen and self.screen.play(self.wanted(), self.running and self.settings.presents):
            self.buyer.step(self, self.screen.window)
            self.track(self.buyer.state)
            return True
        return False

    def wanted(self):
        """The kinds of cookies to catch right now."""
        return [kind for kind, setting in SETTING_FOR.items() if self.running and getattr(self.settings, setting)]

    def play_inside(self, turn):
        """One round, four times a second. No picture of the game is needed."""
        inside, settings = self.inside, self.settings
        if self.screen and turn % 4 == 0:
            self.screen.follow(inside.latest.get("cookie"))
        self.suite.sync(self.running)
        inside.look(full=turn % 8 == 0)
        if turn % 4 == 0:
            inside.order(do="insight")
        if self.running and not self.holding and not inside.latest.get("ascending"):
            if kinds := self.wanted():
                inside.pop(kinds, LAST_SECONDS if settings.golden_first else 0)
            for order, wanted, every in (("fortune", settings.fortunes, 4), ("lump", settings.lumps, 40)):
                if wanted and turn % every == 0:
                    inside.order(do=order)
            keep = self.buyer.present_reserve(self.bank)
            if settings.presents and keep is not None and turn % 20 == 0:
                inside.order(do="evolve", keep=keep)
        self.shop()
        self.track(inside.state)

    def shop(self):
        """Let the buyer act. A plan made on the copy must never be carried out in the real game, or the other way round."""
        if not self.suite.unsettled and time.time() >= self.quiet_until:
            self.buyer.step(self)

    def track(self, state):
        """Count what was really baked. Blatant mode doesn't count."""
        if self.suite.cheating or time.time() < self.quiet_until:
            self.session.add(time.time(), None)
        elif state is not None and state is not self.tracked:
            self.tracked = state
            self.session.add(state.saved_at, state.total_baked)

    # News from inside the game

    def hear(self, message):
        kind = message.get("type")
        if self.suite.hear(message):
            return
        if kind == "state":
            self.bank = message["bank"]
            made = message.get("made") or 0
            if made > self.made:
                self.count_clicks(made - self.made)
            self.made = made
            self.alert(message)
        elif kind == "popped":
            self.caught(message["kind"])
        elif kind == "bought":
            self.buyer.answered(self, message)
        elif kind == "present":
            self.tally("present", f"Opened a Santa present for {short(message.get('price'))}")
        elif kind == "fortune" and message.get("ok"):
            self.tally("fortune", "Caught a fortune in the news")
        elif kind == "lump":
            amount = message["amount"]
            self.tally("lump", "Harvested a sugar lump" if amount == 1 else f"Harvested {amount} sugar lumps", amount)
        elif kind == "stranger" and not self.warned:
            self.warned = True
            self.note("info", "The in-game part is from another install. Set it up again, then restart the game")
            self.check_installed()
        elif kind == "note":
            self.note(str(message.get("kind") or "info"), str(message.get("text", ""))[:200])

    def alert(self, news):
        """Call the player for things worth coming back for, once each time."""
        boost, waiting = news.get("boost") or 1, news.get("waiting") or {}
        theirs = self.settings.golden_first or "golden cookie" not in self.wanted()  # otherwise it is caught at once
        going_on = {
            "combo": self.settings.alert_combo and boost >= BIG_BOOST and f"Big combo running: {boost:,.0f} times",
            "golden": self.settings.alert_golden and theirs and waiting.get("golden cookie") and "A golden cookie is waiting",
        }
        for name, text in going_on.items():
            if text and name not in self.alerted:
                self.note("alert", text)
        self.alerted = {name for name, text in going_on.items() if text}

    def game_left(self):
        """The game closed or reloaded."""
        self.suite.forget()
        self.buyer.forget_order()
        self.pace, self.made = None, 0
        self.session.add(time.time(), None)
