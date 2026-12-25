"""Judgement calls: what is worth asking about, what to hold back, and what to mention.

Everything here works on numbers it is given. Nothing reads files or the game.
"""

import math
import time
from collections import deque

from .numbers import short

# The save knows upgrades and buildings only by number. Prices are the ones before discounts.
FESTIVE_HAT = 152
ONE_MIND = 69  # the research that starts the Grandmapocalypse
SUGAR_BAKING = 449  # makes unspent sugar lumps worth something
GOLDEN_SWITCH = 331  # bought means golden cookies are switched off
CRUMBLY_EGG = 324  # the dragon's
SEASON_SWITCHER = 181
PERMANENT_SLOTS = (264, 265, 266, 267, 268)
FARM = 2
WITH_MINIGAMES = (FARM, 5, 6, 7)  # Farm, Bank, Temple and Wizard tower
BUILDING_PRICES = (15, 100, 1100, 12e3, 13e4, 1.4e6, 2e7, 3.3e8, 5.1e9, 7.5e10, 1e12, 1.4e13, 1.7e14, 2.1e15, 2.6e16,
                   3.1e17, 7.1e19, 1.2e22, 1.9e24, 5.4e26)
LUCKY_DAY, SERENDIPITY, GET_LUCKY = 52, 53, 86
GOLDEN_UPGRADES = {
    LUCKY_DAY: ("Lucky day", 777_777_777, "Golden cookies would show up twice as often."),
    SERENDIPITY: ("Serendipity", 77_777_777_777, "Golden cookies would show up twice as often again."),
    GET_LUCKY: ("Get lucky", 77_777_777_777_777, "Golden cookie effects would last twice as long."),
}
GOLDEN_NAMES = {name for name, *_ in GOLDEN_UPGRADES.values()} | {"Golden goose egg"}

BIG_SECONDS = 600  # of income
SMALL_CHANGE = 1000  # never worth a question, however slow the start is

# "Lucky!" pays 15% of the bank, up to 900 seconds of production. A Frenzy makes that seven times as much.
FULL_LUCKY = 900 / 0.15
FULL_LUCKY_IN_FRENZY = FULL_LUCKY * 7
LUCKY_CHANCE = 0.42  # share of golden cookies that are Lucky
SPACING = (447, 232, 121)  # average seconds between golden cookies with 0, 1 and 2 of the upgrades for it
FRENZY_PAYBACK = 2600  # seconds until the extra bank for a Lucky during a Frenzy has paid off

FIRST_ASCENSION = 365  # prestige levels that buy a good first set of heavenly upgrades
LUMP_STEPS = (50, 10)
LEFTOVERS = 0.01  # share of the run's cookies in wrinklers that is worth a word before ascending
BORN_AGAIN = 1  # the challenge run, in which heavenly upgrades and sugar lumps do nothing


def is_big(purchase, state, income=None) -> bool:
    """Whether a purchase is a milestone. `income` can include clicks; without it only production counts."""
    if purchase.kind == "building":
        owned = state.buildings[purchase.index].owned if purchase.index < len(state.buildings) else 0
        if owned == 0:
            return True
    elif purchase.name in GOLDEN_NAMES or purchase.name.startswith("Kitten "):
        return True
    return purchase.price > max(SMALL_CHANGE, BIG_SECONDS * (income or state.cps))


def lucky_reserve(state, best_payback_seconds) -> float:
    """Cookies to keep for a full Lucky, or 0 while spending them pays off sooner."""
    if state.cps <= 0 or GOLDEN_SWITCH in state.upgrades_bought:
        return 0.0
    faster = len({LUCKY_DAY, SERENDIPITY} & state.upgrades_bought)
    if GET_LUCKY in state.upgrades_bought and faster == 2 and best_payback_seconds > FRENZY_PAYBACK:
        return FULL_LUCKY_IN_FRENZY * state.cps
    payback = FULL_LUCKY * SPACING[faster] / (900 * LUCKY_CHANCE)
    return FULL_LUCKY * state.cps if best_payback_seconds > payback else 0.0


def prestige_gain(state) -> int:
    """Prestige levels that ascending now would add. Can be one too low after the first ascension."""
    # The cookies of earlier runs aren't in the state, but the prestige they gave is.
    earlier = state.prestige**3 * 1e12
    levels = math.floor(((earlier + state.total_baked) / 1e12) ** (1 / 3) + 1e-9)
    return max(0, levels - int(state.prestige))


def reminder(state, now, dismissed=(), rate=None, ascending=False, handled=()) -> dict | None:
    """The most useful hint that hasn't been dismissed, or None.

    `now` is Unix time. `rate` is Session.lately: without it nothing is said about ascending again, because it takes
    that to tell whether a run has slowed down. `ascending` means that the heavenly screen is showing. `handled` are
    the first letters of hints about decisions that the autopilot has taken over.
    """
    if any(buff.name == "Click frenzy" and buff.ends_at > now for buff in state.buffs):
        return None  # not the moment to read
    hints = (slot_hint,) if ascending else CHALLENGE_HINTS if state.ascension_mode == BORN_AGAIN else HINTS
    for hint in hints:
        found = hint(state, now, rate)
        if found and found["id"] not in dismissed and not found["id"].startswith(tuple(handled)):
            return found
    return None


def christmas_hint(state, now, rate):
    """The festive hat is only sold in the Christmas season, which the game runs from 15 to 31 December."""
    date = time.localtime(now)
    if state.season != "christmas" or date.tm_mon != 12 or date.tm_mday < 15:
        return None
    if FESTIVE_HAT in state.upgrades_bought or FESTIVE_HAT not in state.upgrades_unlocked:
        return None
    left = 31 - date.tm_mday
    when = "tonight" if left == 0 else "tomorrow night" if left == 1 else "on 31 December"
    return {
        "id": f"christmas-{date.tm_year}" + ("-ending" if left <= 2 else ""),
        "text": f'Christmas ends {when}. "A festive hat" costs only a few cookies and starts something new.',
    }


def golden_hint(state, now, rate):
    for number, (name, price, effect) in GOLDEN_UPGRADES.items():
        on_offer = number in state.upgrades_unlocked - state.upgrades_bought - state.vaulted
        if on_offer and state.cookies + BIG_SECONDS * state.cps >= price:
            return {"id": f"golden-{number}", "text": f'"{name}" is within reach. {effect}'}
    return None


def research_hint(state, now, rate):
    if ONE_MIND not in state.upgrades_unlocked - state.upgrades_bought - state.vaulted:
        return None
    return {
        "id": "one-mind",
        "text": "The next research changes the mood of the whole bakery, and undoing it takes a while. "
                "It suits a game left running more than catching golden cookies.",
    }


def slowed_down(state, now, rate):
    """Whether prestige now grows more slowly than it did on average in this run.

    Growth counts the way it adds to production, and a run gets five minutes for its start.
    """
    if rate is None:
        return False
    baked = state.prestige**3 * 1e12 + state.total_baked  # in every run together
    prestige = (baked / 1e12) ** (1 / 3)
    growth = rate / (3 * baked) * prestige / (100 + prestige)
    average = math.log((100 + prestige) / (100 + state.prestige)) / (max(0, now - state.run_started) + 300)
    return growth <= average


def good_moment(state, now, rate):
    """(prestige that ascending would add, a step that rises when it doubles), or None while going on is better."""
    gain, sensible = prestige_gain(state), max(FIRST_ASCENSION, int(state.prestige))
    if gain < sensible or state.prestige and not slowed_down(state, now, rate):
        return None
    return gain, sensible * 2 ** int(math.log2(gain / sensible))


def leftovers_hint(state, now, rate):
    """Comes before the hint to ascend, because wrinklers only give the cookies back if they are popped first."""
    moment = good_moment(state, now, rate)
    if not moment or state.in_wrinklers < LEFTOVERS * state.total_baked:
        return None
    return {
        "id": f"leftovers-{int(state.prestige)}-{moment[1]}",
        "text": "This is a fair time to ascend, but something around the big cookie is still holding cookies for you. "
                "Get them first, or they are gone.",
    }


def ascension_hint(state, now, rate):
    """Speaks up at a sensible gain once the run has slowed down, and again each time that gain has doubled."""
    moment = good_moment(state, now, rate)
    if not moment:
        return None
    gain, step = moment
    if state.prestige:
        text = (f"This run has slowed down, and a fresh start would earn {short(gain)} prestige levels. "
                "That at least doubles what you have, so it's a fair time to ascend.")
    else:
        text = (f"Ascending now would earn {short(gain)} prestige levels. "
                "You would start over, but bake faster for good. No rush, it's your call.")
    return {"id": f"ascend-{int(state.prestige)}-{step}", "text": text}


def slot_hint(state, now, rate):
    """For the heavenly screen, the only place where a slot can be filled."""
    slots = zip(PERMANENT_SLOTS, state.permanent_slots, strict=False)
    if not any(number in state.upgrades_bought and upgrade == -1 for number, upgrade in slots):
        return None
    return {
        "id": f"slot-{int(state.prestige)}",
        "text": "You have an empty slot up here. Click it and choose something before you reincarnate.",
    }


def wrinkler_hint(state, now, rate):
    if not state.wrinklers or state.wrinklers_popped:
        return None
    return {
        "id": "first-wrinkler",
        "text": "These creatures slow you down, but they give back more than they eat. No rush to chase them off.",
    }


def dragon_hint(state, now, rate):
    """The first lessons cost cookies, the next twenty a hundred of one building each, from Cursors up."""
    level, lesson = state.dragon_level, state.dragon_level - 5
    if CRUMBLY_EGG not in state.upgrades_bought:
        return None
    if lesson < 0:
        if state.cookies < 20 * 1e6 * 2**level:
            return None
        pet = "egg" if level < 4 else "dragon"
        return {"id": "dragon-egg", "text": f"Your {pet} is cheap to look after for now. It only wants cookies at first."}
    if lesson >= min(len(BUILDING_PRICES), len(state.buildings)) or state.buildings[lesson].owned < 100 or state.cps <= 0:
        return None
    # The last hundred cost about this much together. Logarithms, because such numbers can get too big.
    rebuilding = math.log(BUILDING_PRICES[lesson] / 0.15) + state.buildings[lesson].owned * math.log(1.15)
    if rebuilding > math.log(BIG_SECONDS * state.cps):
        return None
    return {
        "id": "dragon-lesson",
        "text": "Your dragon's next lesson costs 100 buildings that you could rebuild in about ten minutes.",
    }


def season_hint(state, now, rate):
    price = 1e9 + 60 * state.cps * 1.5**state.season_uses
    if SEASON_SWITCHER not in state.upgrades_bought or state.season or state.cookies < 50 * price:
        return None
    return {
        "id": "season",
        "text": "Changing the season is cheap right now. The price climbs each time you do it in this run.",
    }


def lump_hint(state, now, rate):
    levels = [building.level for building in state.buildings]
    owns_farm = len(levels) > FARM and state.buildings[FARM].owned > 0
    if state.lumps >= 1 and owns_farm and not any(levels[i] for i in WITH_MINIGAMES if i < len(levels)):
        return {"id": "lumps-first", "text": "Four of your buildings are hiding something. One sugar lump opens one of them."}
    step = next((step for step in LUMP_STEPS if state.lumps >= step), None)
    if step is None or SUGAR_BAKING in state.upgrades_bought:
        return None
    return {"id": f"lumps-{step}", "text": f"You have {short(state.lumps)} sugar lumps saved up, if you'd like to spend some."}


# The most pressing first. Only one shows at a time.
HINTS = (christmas_hint, golden_hint, research_hint, leftovers_hint, ascension_hint, wrinkler_hint, lump_hint, dragon_hint,
         season_hint)
CHALLENGE_HINTS = (christmas_hint, golden_hint, research_hint, wrinkler_hint)


class Session:
    """What was baked while playing. Time in which nothing was baked for long isn't counted."""

    LONGEST = 150  # seconds without news before it counts as a break; saves come every 60

    def __init__(self):
        self.seconds = 0.0
        self.earned = 0.0
        self.minutes = deque(maxlen=60)  # cookies baked in each minute of play, the last one unfinished
        self.last = None  # (time, total) when the total last changed

    def add(self, now, total):
        """Take in the time in seconds and the cookies baked this run. A total of None marks a break."""
        if total is None:
            self.last = None
            return
        if self.last is None:
            self.last = now, total
            return
        if total == self.last[1]:
            return
        seconds, baked = now - self.last[0], total - self.last[1]
        self.last = now, total
        # The total falls when the player ascends or loads another save.
        if baked > 0 and 0 < seconds <= self.LONGEST:
            self.book(seconds, baked)

    def book(self, seconds, baked):
        """Spread the cookies evenly over the minutes they were baked in."""
        rate = baked / seconds
        self.earned += baked
        while seconds > 0:
            room = 60 - self.seconds % 60
            if room == 60 or not self.minutes:
                self.minutes.append(0.0)
            part = min(seconds, room)
            self.minutes[-1] += rate * part
            seconds -= part
            # Whole minutes are kept exact so that rounding can't skip one.
            self.seconds = round(self.seconds + part) if part == room else self.seconds + part

    @property
    def per_hour(self):
        return self.earned / self.seconds * 3600 if self.seconds else 0.0

    @property
    def history(self):
        """Cookies per second in each of the last 60 minutes of play, oldest first."""
        minutes, unfinished = list(self.minutes), self.seconds % 60
        if unfinished and len(minutes) > 1 and unfinished < 5:
            minutes.pop()  # too short to say anything yet
            unfinished = 0
        rates = [baked / 60 for baked in minutes]
        if unfinished and rates:
            rates[-1] = minutes[-1] / unfinished
        return rates

    @property
    def lately(self):
        """Cookies per second over the last half hour of play, or None for the first ten minutes.

        Shorter stretches say little, because a single golden cookie can bring in as much as minutes of baking.
        """
        minutes = list(self.minutes)
        if self.seconds % 60:
            minutes.pop()
        recent = minutes[-30:]
        return sum(recent) / (60 * len(recent)) if len(recent) >= 10 else None
