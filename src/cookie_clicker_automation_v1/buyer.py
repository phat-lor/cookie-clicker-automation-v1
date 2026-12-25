"""Buy buildings and upgrades with the cookies in the bank, one honest click at a time.

The save file, written by the game every minute, says what is owned. The picture of the
store says what can be bought right now. Both have to agree before anything is clicked.
"""

import threading
import time
from dataclasses import replace

from . import coach
from .art import find_save
from .log import log
from .numbers import short
from .state import SaveError, load_state
from .strategy import choose, gifts_waiting

PATIENCE = 60  # seconds to wait for an answer before buying something smaller
GARDEN_FUND = 3600  # seconds of income
FARM = 2  # its place in the store
HOVER_ROW = 5  # upgrades past the first row only show while the mouse is over them


def say_duration(seconds):
    if seconds < 90:
        return f"{max(1, round(seconds))} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    return f"{seconds / 3600:.1f} hours"


class Buyer:
    def __init__(self, settings, art):
        self.settings = settings
        self.save = find_save(art)
        self.source = art.parent / "main.js"
        self.lock = threading.Lock()
        self.state = None
        self.save_time = 0.0
        self.started = time.time()
        self.changed = False  # bought something the save doesn't know about yet
        self.target = None
        self.hint = ""  # what is stopping a purchase, for the HUD
        self.approved = None  # (name, price) the player said yes to
        self.yes_at = 0.0  # a second press right after the first is the same yes
        self.asked = None  # (name, since when) of the purchase waiting for a yes
        self.skipped = {}  # name -> when it may be suggested again
        self.refused = ""  # what the game wouldn't sell last time
        self.not_before = 0.0
        self.question, self.answer, self.thought_at = None, None, 0.0  # the latest plan and what it was for
        self.seen = -1  # which look at the game the plan is based on
        self.bought_at = -1
        self.settle = 0.0
        self.bought_moment = -99.0
        self.pending = None  # (purchase, bank before, title time, moment of the click)

    # For the HUD

    def approve(self, name):
        """A yes is for what is on offer now, so pressing twice doesn't buy the next one too."""
        target, now = self.target, time.monotonic()
        if target and target.name == name and now - self.yes_at > 0.5:
            self.approved, self.yes_at = (name, target.price), now

    def skip(self, name):
        if isinstance(name, str):
            self.skipped[name] = time.monotonic() + 600

    def reserve(self):
        """Cookies to leave in the bank."""
        if self.state is None:
            return 0
        kept = self.settings.reserve_minutes * 60 * self.state.cps
        # The gardener could never afford the rarer seeds otherwise. What pays off within the hour comes first, or a new
        # run would take three times as long to get going.
        garden = self.settings.extras.get("auto_garden") and any(b.level for b in self.state.buildings[FARM:FARM + 1])
        if garden and self.target and self.target.payback > GARDEN_FUND:
            kept = max(kept, GARDEN_FUND * self.state.cps)
        # Upgrades that make golden cookies better are worth more than one full Lucky.
        if self.settings.lucky_bank and self.target and self.target.name not in coach.GOLDEN_NAMES:
            kept = max(kept, coach.lucky_reserve(self.state, self.target.payback))
        return kept

    @property
    def eager(self):
        """Whether it bought something through the mod just now, so there may be more to buy."""
        return time.monotonic() - self.bought_moment < 1

    def present_reserve(self, bank):
        """Cookies a Santa present must leave in the bank, or None if none should be opened."""
        if self.state is None or self.settings.buying == "off":
            return None
        # Every present makes the gifts from earlier ones three times as expensive, so those come first.
        rate = self.settings.rate if self.settings.big_cookie else 0
        if self.settings.buying == "auto" and gifts_waiting(self.state, rate, self.source, self.allowed):
            return None
        # A player who wants to be asked still gets presents, as long as they cost next to nothing.
        return max(self.reserve(), (bank or 0) * 0.9 if self.settings.buying == "ask" else 0)

    def must_ask(self, target):
        """Whether this purchase needs the player's yes first."""
        if self.approved and self.approved[0] == target.name and target.price <= self.approved[1] * 1.01:
            return False
        return self.settings.buying == "ask" or (self.settings.ask_big and coach.is_big(target, self.state))

    def summary(self, bank):
        with self.lock:
            target, state = self.target, self.state
        if target is None or state is None:
            return None
        needed = target.price + self.reserve()
        bank = bank or 0
        affordable = bank >= needed
        if self.hint and affordable:
            detail = self.hint
        elif affordable:
            detail = target.reason[0].upper() + target.reason[1:] + "."
        else:
            income = getattr(target, "income", 0) or state.cps  # with clicks, if known
            wait = (needed - bank) / income if income else 0
            detail = f"Ready in about {say_duration(wait)}." if wait else "Saving up."
        return {
            "name": target.name, "price_text": short(target.price), "affordable": affordable,
            "progress": min(1, bank / needed) if needed else 1, "detail": detail,
            "ask": affordable and self.must_ask(target),
        }

    # Deciding

    def allowed(self, purchase):
        if purchase.section == "research":
            return False  # leads to the Grandmapocalypse, which is the player's call
        if self.skipped.get(purchase.name, 0) > time.monotonic():
            return False
        return self.settings.buy_buildings if purchase.kind == "building" else self.settings.buy_upgrades

    def refresh(self):
        """Read the save again if the game has written a new one."""
        try:
            written = self.save.stat().st_mtime
            if written == self.save_time:
                return
            state = load_state(self.save)
        except (OSError, SaveError):
            return  # caught mid-write; try again shortly
        self.save_time, self.changed = written, False
        with self.lock:
            self.state = state

    def step(self, bot, window=None):
        """Called a few times a second by the bot. Without a window it buys through the mod."""
        pending = self.pending
        if pending and (len(pending) == 4) == bool(window):
            self.check_pending(bot) if window else self.await_answer(pending)
            return
        if pending:  # made the other way, so nobody will say how it went
            self.pending, self.started = None, time.time()
        if window:
            self.refresh()
        elif bot.inside.state_number != self.seen:
            self.seen = bot.inside.state_number
            with self.lock:
                self.state = bot.inside.state
        if self.state is None or bot.bank is None or self.settings.buying == "off":
            with self.lock:
                self.target = None
            return
        rate = self.settings.rate if self.settings.big_cookie else 0  # also while paused, so Start changes no offer
        target = self.plan(bot.bank, rate)
        with self.lock:
            self.target = target
        if target is None or not bot.running or time.monotonic() < self.not_before:
            return
        if bot.bank < target.price + self.reserve():
            self.hint = ""
            return
        if self.must_ask(target):
            self.hint = ""
            target = self.meanwhile(target, bot, rate)
            if target is None:
                return
        else:
            self.asked = None
        if window is None:
            if not bot.holding:
                self.order(bot, target)
            return
        if self.save_time < self.started:
            # Anything bought since the last save is missing from it.
            self.hint = "Starts buying after the game's next save, within a minute."
            return
        if target.kind == "upgrade" and self.changed:
            # Buying buildings can unlock upgrades and shift the row, so check with a new save.
            self.hint = "Checking the store after the game's next save."
            return
        if not bot.screen.busy(window):
            self.buy(bot, window, target)

    def plan(self, bank, rate):
        """The best purchase. Thinking it over again is only worth it when something has changed."""
        question = (id(self.state), rate, self.settings.buy_buildings, self.settings.buy_upgrades, len(self.skipped))
        now = time.monotonic()
        if question != self.question or now - self.thought_at > 1:
            self.question, self.thought_at = question, now
            state = replace(self.state, cookies=bank)
            self.answer = choose(state, rate, self.source, self.allowed)
            if self.asked and self.answer and self.answer.name != self.asked[0]:
                # An open question stays the same, so a button never changes under the pointer.
                same = choose(state, rate, self.source, lambda p: self.allowed(p) and p.name == self.asked[0])
                self.answer = same if same and not same.wait else self.answer
        return self.answer

    def meanwhile(self, big, bot, rate):
        """Something small to buy while a big purchase waits for an answer, so nothing stalls."""
        now = time.monotonic()
        if self.asked is None or self.asked[0] != big.name:
            self.asked = (big.name, now)
        if self.settings.buying == "ask" or now - self.asked[1] < PATIENCE:
            return None
        small = choose(replace(self.state, cookies=bot.bank), rate, self.source,
                       lambda p: self.allowed(p) and not coach.is_big(p, self.state))
        return small if small and bot.bank >= small.price + self.reserve() else None

    # Buying through the mod, which answers every order

    def order(self, bot, target):
        if self.settle > time.monotonic() and self.seen == self.bought_at:
            return  # wait for a look at the game that includes the last purchase
        self.approved = None
        self.pending = (target, time.monotonic())  # first, because the answer can be quick
        if not bot.inside.buy(target.kind, target.name, target.price * 1.001 + 1):
            self.pending = None

    def forget_order(self):
        """The game closed before it could answer."""
        pending = self.pending
        if pending and len(pending) == 2:
            self.pending = None

    def await_answer(self, pending):
        if time.monotonic() - pending[1] > 5:
            self.pending = None

    def answered(self, bot, message):
        """The game says whether the purchase went through."""
        pending, self.pending = self.pending, None
        if not pending or pending[0].name != message.get("name"):
            return
        self.bought_at, self.settle = self.seen, time.monotonic() + 3
        self.started = time.time()  # the save on disk doesn't know about this one yet
        bot.inside.look(full=True)
        if message.get("ok"):
            self.hint, self.bought_moment, self.refused = "", time.monotonic(), ""
            bot.tally("bought", f"Bought {message['name']} for {short(message.get('price'))}")
        else:
            self.not_before = time.monotonic() + 2
            if self.refused == message["name"]:  # twice, so its price isn't what this believes; go on with something else
                self.skipped[self.refused] = time.monotonic() + 60
            self.refused = message["name"]

    # Buying on screen

    def buy(self, bot, window, target):
        self.not_before = time.monotonic() + 1
        with bot.click_lock:
            spot = self.find(window, target)
            if spot is None:
                return
            window.click(spot.x, spot.y)
        self.approved = None
        self.pending = (target, bot.bank, bot.bank_time, time.monotonic())

    def check_pending(self, bot):
        """Watch the bank after a click. The title lags, so this can take a few seconds."""
        target, before, title_time, clicked = self.pending
        now = time.monotonic()
        if bot.bank_time > clicked + 0.1:
            expected = before + bot.income * (bot.bank_time - title_time)
            # A purchase worth a few seconds of income is lost in the noise; the next save settles it.
            if expected - bot.bank > target.price * 0.5 or target.price < bot.income * 5:
                self.bought(bot, target)
                return
        if now - clicked > 5:
            self.pending = None
            self.hint = "That didn't go through. Trying again shortly."
            self.not_before = now + 10
            log(f"Could not confirm buying {target.name}")

    def bought(self, bot, target):
        self.pending, self.hint, self.changed = None, "", True
        with self.lock:
            self.state = self.with_purchase(target)
        bot.tally("bought", f"Bought {target.name} for {short(target.price)}")

    def find(self, window, target):
        """Where to click for this purchase, or None if the store doesn't agree with the plan."""
        store = self.look(window)
        if store is None or store.buying is not True or store.amount != 1:
            self.hint = "Set the store to Buy and 1, and scroll it to the top."
            return None
        if target.kind == "upgrade" and target.index >= HOVER_ROW and store.upgrades:
            window.hover(store.upgrades[0].x, store.upgrades[0].y)
            time.sleep(0.4)
            store = self.look(window)
            if store is None:
                return None
        shelf = store.buildings if target.kind == "building" else store.upgrades
        spot = shelf[target.index] if target.index < len(shelf) else None
        if spot is None or not spot.affordable:
            self.hint = "Waiting for the store to show it."
            return None
        return spot

    @staticmethod
    def look(window):
        image = window.capture()
        if image is None:
            return None
        from .store import read_store

        return read_store(image)

    def with_purchase(self, target):
        """The state as it should be now, until the next save confirms it."""
        state = self.state
        if target.kind == "building":
            buildings = list(state.buildings)
            buildings[target.index] = replace(buildings[target.index], owned=buildings[target.index].owned + 1)
            return replace(state, buildings=tuple(buildings))
        # The upgrade's number isn't in the plan, so set it aside until the next save.
        self.skipped[target.name] = time.monotonic() + 90
        return state
