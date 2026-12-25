"""Plays a first run of Cookie Clicker in about a second, to measure buying rules.

Production, clicks and prices come from strategy.Bakery. This adds what happens over time: golden cookies,
reindeer, Santa, achievements and unlocks, with the odds and timing in main.js. Everything grows steadily
between two events, so it jumps from one event to the next. check_real_game.py compares it with the game.

Left out: sugar lumps, wrinklers, minigames, fortunes and achievements that take a special action.
"""

import math
import random
import re
import time
from collections import Counter
from itertools import pairwise
from pathlib import Path

from cookie_clicker_automation_v1.art import find_art
from cookie_clicker_automation_v1.state import Building, GameState
from cookie_clicker_automation_v1.strategy import (
    Bakery,
    gifts_waiting,
    load_game,
    read_list,
)

GOALS = (1e6, 1e9, 1e12, 1e15, 4.86e19)  # cookies baked; the last one is 365 prestige levels
FPS = 30
PURCHASE_GAP = 0.25  # seconds between purchases, because the bot decides four times a second
REACTION = 0.12  # seconds until something on screen is clicked
LONGEST = 400 * 3600
STORM = 3600  # seconds of production in the drops of each second of a Cookie storm, if all are caught
HEAVENLY = ("Legacy", "Heavenly chip secret", "Heavenly cookie stand", "Heavenly bakery", "Heavenly confectionery",
            "Heavenly key")  # each opens the next one
RULE = re.compile(r"if \(((?:Game\.)?\w+)>=([\d.e+]+)\) (\{[^}]*\}|[^;{]*;)")
RESULT = re.compile(r"Game\.(Win|Unlock)\('((?:\\.|[^'\\])*)'\)")


class Facts:
    """What the simulation needs from main.js, read once."""

    def __init__(self, source_path=None):
        path = Path(source_path) if source_path else find_art().parent / "main.js"
        source = path.read_text(encoding="utf-8")
        self.game = load_game(source_path)
        self.upgrades = {upgrade.name: upgrade for upgrade in self.game.upgrades}
        # Cookies that appear once enough has been baked, as (cookies baked, upgrade, upgrades it needs).
        self.by_baking = sorted(
            (u.unlock[0][1], u.id, tuple(name for name, _ in u.unlock[1:])) for u in self.game.upgrades
            if u.unlock and u.unlock[0][0] == "total baked")
        # Lines such as: if (Game.goldenClicks>=7) Game.Unlock('Lucky day');
        self.rules = {}
        for counted, least, action in RULE.findall(source):
            for kind, name in RESULT.findall(action):
                self.rules.setdefault(counted, []).append((float(least), kind, name.replace("\\", "")))
        self.gifts = read_list(source, "Game.santaDrops")
        self.biscuits = read_list(source, "Game.reindeerDrops")
        self.grandmas = [u for u in self.game.upgrades if u.tier == "grandma"]


class Simulation:
    """One game, played with some buying rule from an empty save or from the state in `start`."""

    def __init__(self, facts, choose, clicks, seed, season="christmas", goals=GOALS, gap=PURCHASE_GAP,
                 reserve=None, catches=True, start=None, gifts_first=False):
        self.facts, self.choose, self.clicks, self.seed, self.season = facts, choose, clicks, seed, season
        self.gap = gap
        start = start or GameState()
        self.reserve = reserve  # cookies to keep in the bank, from (simulation, purchase)
        self.catches = catches
        self.gifts_first = gifts_first  # let Santa wait until his gifts are bought, as each level triples their price
        self.goals = list(goals)
        self.times = {}  # goal -> seconds it took
        self.purchases = []  # (time, name, price)
        self.earned = Counter()  # cookies by where they came from
        self.time, self.last_purchase = 0.0, -math.inf
        self.start, self.bank, self.baked = start, start.cookies, start.total_baked
        self.amounts = [building.owned for building in start.buildings] or [0] * len(facts.game.buildings)
        self.made = [0.0] * len(self.amounts)  # cookies made by each building
        self.unlocked, self.bought = set(start.upgrades_unlocked), set(start.upgrades_bought)
        self.handmade = max((least for least, kind, name in facts.rules["Game.handmadeCookies"]
                             if kind == "Unlock" and facts.upgrades[name].id in self.unlocked), default=0.0)
        self.won = {f"{count} {name}" for name, owned, counts in
                    zip(facts.game.buildings, self.amounts, facts.game.milestones) for count in counts if owned >= count}
        self.golden, self.reindeer, self.santa = start.golden_clicks, 0, start.santa_level
        self.baking = self.records = 0  # how far the lists of cookies and of production records have come
        self.effects = {}  # name -> [end, times production, times clicks]
        self.last_effect, self.chain = "", 0
        self.started = time.time()  # only for the birthday cookie, which grows by the year
        self.look_again()
        self.next_golden = self.next_golden_cookie() if catches else math.inf
        self.next_reindeer = self.next_reindeer_time() if catches and season == "christmas" else math.inf

    def luck(self, kind, number):
        """Random numbers for one event. The same event gets the same luck whatever the rule buys."""
        return random.Random(f"{self.seed}/{kind}/{number}")

    def owns(self, name):
        return self.facts.upgrades[name].id in self.bought

    # The bakery

    def look_again(self):
        """Take in what changed and decide what to buy next."""
        self.changed = True
        while self.changed:
            self.changed = False
            self.check()
            self.state = GameState(
                cookies=self.bank, total_baked=self.baked, buildings=tuple(map(Building, self.amounts)),
                upgrades_unlocked=frozenset(self.unlocked), upgrades_bought=frozenset(self.bought), season=self.season,
                santa_level=self.santa, golden_clicks=self.golden, prestige=self.start.prestige,
                # A save says how many are won, not which. A later run wins the same ones again first.
                achievements=max(self.start.achievements, len(self.won)))
            self.bakery = Bakery(self.facts.game, self.state, self.started)
            self.cps = self.bakery.cps()
            while self.cps >= 10 ** math.floor(self.records * 1.2):
                self.win(f"{10 ** math.floor(self.records * 1.2)} per second")
                self.records += 1
        buildings = self.bakery.by_building()
        self.parts = [made / max(1e-9, sum(buildings)) for made in buildings]
        self.set_pace()
        self.target = self.choose(self.state, self.clicks)
        self.santa_waits = self.gifts_first and gifts_waiting(self.state, self.clicks)

    def set_pace(self):
        """Cookies per second right now, with the effects that are running."""
        production, clicking = self.cps, 1.0
        for _, times_production, times_clicks in self.effects.values():
            production *= times_production
            clicking *= times_clicks
        self.production = production
        self.clicking = self.clicks * self.bakery.per_click(production) * clicking
        self.storm = STORM * production if "storm" in self.effects else 0.0
        self.pace = self.production + self.clicking + self.storm

    def advance(self, moment):
        """Let time pass until some moment."""
        seconds = max(0.0, moment - self.time)
        while self.goals and self.pace and self.baked + self.pace * seconds >= self.goals[0]:
            goal = self.goals.pop(0)
            self.times[goal] = self.time + (goal - self.baked) / self.pace
        for source in ("production", "clicking", "storm"):
            self.earned[source] += getattr(self, source) * seconds
        for index, part in enumerate(self.parts):
            self.made[index] += part * self.production * seconds
        self.bank += self.pace * seconds
        self.baked += self.pace * seconds
        self.handmade += self.clicking * seconds
        self.time += seconds

    def earn(self, cookies, source):
        self.bank += cookies
        self.baked += cookies
        self.earned[source] += cookies
        while self.goals and self.baked >= self.goals[0]:
            self.times[self.goals.pop(0)] = self.time

    # Playing

    def play(self):
        """Play until every goal is reached. Returns the seconds each one took."""
        while self.goals and self.time < LONGEST:
            self.step()
        return self.times

    def step(self):
        """Jump to the next event and deal with it."""
        events = self.coming_up()
        event = min(events, key=events.get)
        self.advance(events[event])
        getattr(self, event)()
        if self.changed:
            self.look_again()
        else:
            self.set_pace()

    def coming_up(self):
        """When each kind of event happens next."""
        events = {"buy": math.inf, "catch_golden": self.next_golden, "catch_reindeer": self.next_reindeer,
                  "check": self.next_check()}
        if self.target:
            kept = self.reserve(self, self.target) if self.reserve else 0
            events["buy"] = max(self.when(self.target.price + kept), self.last_purchase + self.gap)
        if self.effects:
            events["end_effects"] = min(end for end, *_ in self.effects.values())
        if self.may_visit_santa():
            ready = self.when(self.santa_price())
            if ready < events["buy"]:
                events["visit_santa"] = math.floor(ready / 5 + 1) * 5  # the bot looks every five seconds
        return events

    def when(self, cookies):
        """When the bank will hold this much."""
        return self.time + max(0.0, cookies - self.bank) / self.pace if self.pace else math.inf

    def buy(self):
        target = self.target
        self.bank = max(0.0, self.bank - target.price)
        self.last_purchase = self.time
        self.purchases.append((self.time, target.name, target.price))
        self.changed = True
        if target.kind == "upgrade":
            upgrade = self.facts.upgrades[target.name]
            assert upgrade.id in self.unlocked and upgrade.id not in self.bought, target.name
            self.bought.add(upgrade.id)
            if target.name == "A festive hat":
                self.unlock(self.luck("hat", 0).choice(self.facts.gifts))
            return
        self.amounts[target.index] += 1
        amount = self.amounts[target.index]
        if amount in self.facts.game.milestones[target.index]:
            self.win(f"{amount} {target.name}")
        for count, upgrade, needs in self.facts.game.openers[target.index]:
            if amount >= count and all(self.bakery.meets(name, least) for name, least in needs):
                self.unlock(upgrade.name)

    def may_visit_santa(self):
        return self.catches and self.santa < 14 and self.owns("A festive hat") and not self.santa_waits

    def santa_price(self):
        return (self.santa + 1) ** (self.santa + 1)

    def visit_santa(self):
        if self.bank <= self.santa_price():
            return
        self.bank -= self.santa_price()
        self.santa += 1
        left = [gift for gift in self.facts.gifts if self.facts.upgrades[gift].id not in self.unlocked]
        if left:
            self.unlock(self.luck("santa", self.santa).choice(left))
        if self.santa == 14:
            self.unlock("Santa's dominion")
        self.changed = True

    # Golden cookies and reindeer

    def spawn(self, kind, number, shortest, longest):
        """When the next one shows up. The chance rises with the fifth power of the time that has passed."""
        window = longest - shortest
        waited = (6 * self.luck(kind, number).expovariate() / (window * FPS)) ** (1 / 6)
        return self.time + shortest + window * min(1.0, waited) + REACTION

    def next_golden_cookie(self):
        if self.chain:
            return self.time + 91 / FPS + REACTION
        half = 0.5 ** (self.owns("Lucky day") + self.owns("Serendipity"))
        return self.spawn("golden", self.golden, 300 * half, 900 * half)

    def next_reindeer_time(self):
        half = 0.5 if self.owns("Reindeer baking grounds") else 1
        return self.spawn("reindeer", self.reindeer, 180 * half, 360 * half)

    def add_effect(self, name, seconds, production=1.0, clicks=1.0):
        """Start an effect, or make it last longer."""
        seconds *= 2 if self.owns("Get lucky") else 1
        end = self.effects[name][0] if name in self.effects else self.time
        self.effects[name] = [end + seconds, production, clicks]

    def end_effects(self):
        self.effects = {name: effect for name, effect in self.effects.items() if effect[0] > self.time + 1e-9}

    def golden_kind(self, luck):
        """What a golden cookie does, picked the way the game does it."""
        if self.chain:
            return "chain"
        kinds = ["frenzy", "lucky"]
        if luck.random() < 0.03 and self.baked >= 100_000:
            kinds += ["chain", "storm"]
        if luck.random() < 0.1:
            kinds.append("click frenzy")
        if luck.random() < 0.25 and sum(self.amounts) >= 10:
            kinds.append("special")
        if luck.random() < 0.8 and self.last_effect in kinds:
            kinds.remove(self.last_effect)
        return luck.choice(kinds)

    def catch_golden(self):
        luck = self.luck("effect", self.golden)
        self.golden += 1
        kind = self.last_effect = self.golden_kind(luck)
        large = [index for index, amount in enumerate(self.amounts) if amount >= 10]
        if kind == "special" and not large:
            kind = "frenzy"
        if kind == "frenzy":
            self.add_effect("frenzy", 77, production=7)
        elif kind == "click frenzy":
            self.add_effect("click frenzy", 13, clicks=777)
        elif kind == "storm":
            self.add_effect("storm", 7)
            self.last_effect = ""  # its drops count as the latest effect
        elif kind == "special":
            building = luck.choice(large)
            self.add_effect(f"special {building}", 30, production=1 + self.amounts[building] / 10)
        elif kind == "lucky":
            self.earn(min(self.bank * 0.15, self.production * 900) + 13, "lucky")
        else:
            self.pay_chain(luck)
        self.win("Early bird")
        self.changed = True
        self.check()
        self.next_golden = self.next_golden_cookie()

    def pay_chain(self, luck):
        """One link of a cookie chain. The next one follows three seconds later."""
        if not self.chain:
            self.chain = max(0, math.ceil(math.log10(max(1, self.bank))) - 10)
        self.chain += 1
        most = min(self.production * 21600, self.bank * 0.5)
        link, following = (max(7, min(10**n * 7 // 9, most)) for n in (self.chain, self.chain + 1))
        self.earn(link, "chain")
        if luck.random() < 0.01 or following >= most:
            self.chain = 0

    def catch_reindeer(self):
        luck = self.luck("gift", self.reindeer)
        self.reindeer += 1
        cookies = max(25, self.production * 60 * (0.75 if "frenzy" in self.effects else 1))
        self.earn(cookies * (2 if self.owns("Ho ho ho-flavored frosting") else 1), "reindeer")
        miss = (0.6 if "Let it snow" in self.won else 0.8) / (1.1 if self.owns("Santa's bottomless bag") else 1)
        if luck.random() > miss:
            self.unlock(luck.choice(self.facts.biscuits))
        self.changed = True
        self.next_reindeer = self.next_reindeer_time()

    # Unlocks and achievements

    def unlock(self, name):
        number = self.facts.upgrades[name].id
        self.changed |= number not in self.unlocked
        self.unlocked.add(number)

    def win(self, name):
        self.changed |= name not in self.won
        self.won.add(name)

    def check(self):
        """What the game looks at every five seconds."""
        by_baking, amounts = self.facts.by_baking, self.amounts
        while self.baking < len(by_baking) and self.baked >= by_baking[self.baking][0]:
            self.baking += 1
        for _, number, needs in by_baking[: self.baking]:
            if number not in self.unlocked and all(name in self.facts.upgrades and self.owns(name) for name in needs):
                self.unlock(self.facts.game.upgrades[number].name)
        for name, following in pairwise(HEAVENLY):
            if self.owns(name):
                self.unlock(following)
        for least in self.baking_achievements():
            self.win(f"{least} baked")
        types = sum(upgrade.id in self.bought for upgrade in self.facts.grandmas)
        counted = {
            "Game.goldenClicks": self.golden, "Game.reindeerClicked": self.reindeer, "Game.santaLevel": self.santa,
            "Game.handmadeCookies": self.handmade, "Game.UpgradesOwned": len(self.bought),
            "Game.milkProgress": len(self.won) / 25, "buildingsOwned": sum(amounts), "minAmount": min(amounts),
        }
        for name, count in counted.items():
            for least, kind, result in self.facts.rules.get(name, ()):
                if count >= least:
                    self.win(result) if kind == "Win" else self.unlock(result)
        for name, done in {
            "Uncanny clicker": self.clicks >= 15 and self.time > 10,
            "You win a cookie": self.baked >= 1e14,
            "Elder": types >= 7, "Veteran": types >= 14,
            "Let it snow": all(map(self.owns, self.facts.biscuits)),
            "Mathematician": all(n >= min(128, 2 ** (19 - i)) for i, n in enumerate(amounts)),
            "Base 10": all(n >= 10 * (20 - i) for i, n in enumerate(amounts)),
        }.items():
            if done:
                self.win(name)
        if types >= 7 and amounts[1] >= 6:
            self.unlock("Bingo center/Research facility")
        if self.season == "christmas" and self.baked >= 25:
            self.unlock("A festive hat")
        for index, made in enumerate(self.made):
            for tier in range(3):
                if made >= 10 ** (12 + index + {0: 7, 1: 6}.get(index, 0) + 7 * tier):
                    self.win(f"production {tier} of {index}")

    def baking_achievements(self, count=40):
        """Totals that win an achievement and are reached: 1, 1,000, 100,000, a million and so on."""
        marks = (1 if n == 0 else 10 ** math.floor(n * 1.5 + 2) for n in range(count))
        return [mark for mark in marks if mark <= self.baked]

    def next_check(self):
        """When the game will next notice something new, on its five second beat."""
        if not self.pace:
            return math.inf
        by_baking, reached = self.facts.by_baking, len(self.baking_achievements())
        goals = [by_baking[self.baking][0]] if self.baking < len(by_baking) else []
        goals.append(1 if reached == 0 else 10 ** math.floor(reached * 1.5 + 2))
        wait = (min(goals) - self.baked) / self.pace
        clicked = [least for least, *_ in self.facts.rules["Game.handmadeCookies"] if least > self.handmade]
        if clicked and self.clicking:
            wait = min(wait, (min(clicked) - self.handmade) / self.clicking)
        return math.floor((self.time + max(0.0, wait)) / 5 + 1) * 5
