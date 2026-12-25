"""Play by looking at the game's window. The fallback on Linux while the mod isn't connected."""

import os
import sys
import time

from . import reindeer
from .numbers import parse_cookies

KEEP_OFF = 450  # pixels at the right that a click meant for a reindeer never goes near: level buttons, the store
SCAN_EVERY = 2  # seconds between careful looks for golden cookies, which stay for 13
FIRST_GO = 8  # seconds the player gets for a golden cookie, which stays for 13
MANY_CLICKS = 4  # a spot that survives this many isn't what it looks like


def can_see():
    return sys.platform == "linux" and bool(os.environ.get("DISPLAY"))


class ScreenPlayer:
    def __init__(self, bot):
        self.bot, self.settings = bot, bot.settings
        self.window = None
        self.vision = None
        self.cookie = None  # (x, y) to click, or None while it isn't visible
        self.radius = 0
        self.cookie_misses = 0
        self.area = None  # the game window on the desktop
        self.shape = None
        self.held_back = False  # waiting because the player is using the mouse
        self.misses = []  # (x, y, clicks, last time) for spots that don't react
        self.sightings = []  # (x, y, first seen) for golden cookies left to the player
        self.next_locate = self.next_scan = self.next_santa = 0.0
        self.part = 0  # of the window, searched last for golden cookies

    @staticmethod
    def open():
        from .window import GameWindow

        return GameWindow()

    def click_cookie(self, window):
        """Click the big cookie once, through the caller's own connection to the window."""
        spot, shape = self.cookie, self.shape
        area = window.area() if window.window or window.find() else None
        # After a change of size the spot is somewhere else, so wait until it has been found again.
        if spot is None or area is None or (shape and shape[:2] != (area[3], area[2])):
            self.held_back = False
            return False
        busy = self.busy(window)
        self.held_back = busy and self.settings.yield_to_mouse
        if busy:
            return False
        with self.bot.click_lock:
            return window.click(*spot)

    def busy(self, window):
        """Whether to hold back for the player. Their own click always goes first."""
        return window.player_is_busy(self.settings.quiet if self.settings.yield_to_mouse else 0)

    def follow(self, cookie):
        """While the mod plays, only keep the HUD's idea of where the game is up to date."""
        self.window = self.window or self.open()
        if self.window.window is None and not self.window.find():
            self.area = self.cookie = None
            return
        self.area = self.window.area()
        x, y, self.radius = cookie or (0, 0, 0)
        self.cookie = (round(x), round(y)) if self.radius else None

    def play(self, wanted, presents):
        """One look at the game, with a click on everything wanted. Returns False if it can't be seen."""
        self.window = self.window or self.open()
        taken = time.monotonic()
        image = self.window.capture()
        if image is None:
            self.area = self.cookie = self.shape = None
            return False
        if self.vision is None:
            from .vision import Vision

            self.vision = Vision(self.bot.art)
        now = time.monotonic()
        self.area = self.window.area()
        self.read_bank()
        if image.shape != self.shape:
            self.cookie, self.shape = None, image.shape
        if self.cookie is None or self.cookie_misses or now >= self.next_locate:
            self.locate_big_cookie(image)
            self.next_locate = now + 5
        # Reindeer cross the window in 4 seconds, however wide it is, so they get a quick look every time.
        if "reindeer" in wanted and (target := self.vision.running(image)):
            self.chase(target, taken)
        elif (still := [kind for kind in wanted if kind != "reindeer"]) and now >= self.next_scan:
            # A wide window is searched a part at a time, so the watch for reindeer never has to wait long.
            parts = max(1, round(image.shape[1] / 900))
            self.part = (self.part + 1) % parts
            self.next_scan = now + SCAN_EVERY / parts
            for target in self.vision.shimmers(image, kinds=still, part=self.part, parts=parts):
                self.catch(target)
        if presents and now >= self.next_santa:
            self.next_santa = now + 5
            button = self.vision.santa_button(image) if self.can_afford_present() else None
            if button and not self.busy(self.window):
                self.press(button)
        return True

    def can_afford_present(self):
        state, bank = self.bot.buyer.state, self.bot.bank
        keep = self.bot.buyer.present_reserve(bank)
        if keep is None or bank is None:
            return False
        return bank - keep > (state.santa_level + 1) ** (state.santa_level + 1)

    def read_bank(self):
        """Read the bank from the title, which the game refreshes every two seconds or so."""
        bot, bank, now = self.bot, parse_cookies(self.window.title()), time.monotonic()
        if bank is not None and bank != bot.bank:
            if bot.bank is not None and bot.bank_time and bank > bot.bank:
                bot.income = (bank - bot.bank) / max(0.5, now - bot.bank_time)
            bot.bank_time = now
        bot.bank = bank

    def locate_big_cookie(self, image):
        found = self.vision.big_cookie(image)
        if found is None:
            self.cookie_misses += 1
            # One bad look is noise. Three means a different screen, where clicking could do harm.
            if self.cookie and self.cookie_misses >= 3:
                self.bot.note("info", "Lost sight of the big cookie")
                self.cookie = None
            return
        self.cookie_misses = 0
        target, self.radius = found
        self.cookie = (target.x, target.y)

    def press(self, target):
        with self.bot.click_lock:
            return self.window.click(target.x, target.y)

    def catch(self, target):
        if not self.settings.golden_first or self.waited(target):
            self.pop(target)

    def waited(self, target):
        """Whether the player has had their chance at this golden cookie."""
        now = time.monotonic()
        self.sightings = [s for s in self.sightings if now - s[2] < 60]
        for x, y, first in self.sightings:
            if abs(x - target.x) < 30 and abs(y - target.y) < 30:
                return now - first >= FIRST_GO
        self.sightings.append((target.x, target.y, now))
        return False

    def pop(self, target):
        """Click a golden cookie, checking first that it is still there."""
        now = time.monotonic()
        self.misses = [m for m in self.misses if now - m[3] < 30]
        spot = next((m for m in self.misses if abs(m[0] - target.x) < 30 and abs(m[1] - target.y) < 30), None)
        if (spot and spot[2] >= MANY_CLICKS) or self.busy(self.window):
            return
        # Something else may be underneath, such as a menu button, so look again.
        fresh = self.window.capture()
        target = fresh is not None and self.vision.confirm(fresh, target.kind, target.x, target.y)
        if not target:
            return
        if self.press(target) and not spot:
            self.bot.caught(target.kind)
        if spot:
            self.misses.remove(spot)
        self.misses.append((target.x, target.y, spot[2] + 1 if spot else 1, now))

    def chase(self, target, seen):
        """Click a running reindeer. The game draws only a few pictures a second when it is busy, and a click waits
        for its next step, so aim at where the reindeer will be by then. Look again after every click."""
        area = self.area
        width = area[2] if area else 1132
        speed, end = width / reindeer.STAY, width - KEEP_OFF
        beat, clicks, lost, drawn = 0.0, 0, 0, None  # beat: seconds between two pictures from the game
        begun = time.monotonic()
        while lost < 2 and time.monotonic() - begun < reindeer.STAY and not self.bot.stop.is_set():
            now = time.monotonic()
            image = self.window.capture()
            if image is None:
                return
            # The next picture can show it a whole step of the game further on.
            spot = self.vision.track(image, target.kind, target.x, target.y, 60, 90 + speed * (now - seen + 0.3), 160)
            if spot is None:
                lost += 1
                self.bot.stop.wait(max(beat, 0.05))
                continue
            lost, fresh = 0, drawn and abs(spot.x - drawn[0]) >= speed * 0.02
            if drawn and not fresh:
                self.bot.stop.wait(0.01)
                continue
            if fresh:
                beat = min(0.4, max(now - drawn[1], beat * 0.8))
            target, seen, drawn = spot, now, (spot.x, now)
            if not fresh:
                continue  # nobody knows how old the first picture is, so wait for the next one
            # Vary the lead a little, in case the game is quicker or slower than its pictures.
            x, y = reindeer.ahead(spot.x, spot.y, width, 0.015 + beat * (1, 0.75, 1.25)[clicks % 3])
            if x > end:
                return
            if not self.busy(self.window):
                with self.bot.click_lock:
                    clicks += bool(self.window.click(x, y))
        if clicks and lost and target.x + speed * 3 * beat < end and self.is_gone(max(beat, 0.05)):
            self.bot.caught(target.kind)

    def is_gone(self, wait):
        """A second opinion, so that only real catches are counted."""
        self.bot.stop.wait(wait)
        image = self.window.capture()
        return image is not None and self.vision.running(image) is None
