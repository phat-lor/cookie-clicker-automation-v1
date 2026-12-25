"""Decide what to buy next, using the rules in the game's own source code.

Every offer is scored as price / income + price / extra income, and the lowest score wins. That is the order
in which any two purchases are done soonest, so small things on the way to a big one come first by themselves.
A building that is a few short of opening an upgrade is also scored as one package with that upgrade.

Extra income comes from a small copy of the game's production formulas, fed with the numbers in main.js.
It leaves out dragon auras, garden plants, pantheon gods and unshackled upgrades, which only appear much
later in the game. tools/benchmark plays whole games to measure how good the choices are.
"""

import ast
import copy
import math
import operator
import re
import time
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from .art import find_art
from .numbers import short
from .state import base_cps, round_to_two_digits

# Never bought, whatever they would earn. The browser script has the same list, NEVER in browser/companion.js.
EXCLUDED = {
    # The game sells these two like any other upgrade, but starting research or the dragon is up to the player.
    "research": {"Bingo center/Research facility"},
    "dragon": {"A crumbly egg"},
    "Grandmapocalypse": {
        "One mind", "Communal brainsweep", "Elder Pact", "Elder Pledge", "Elder Covenant",
        "Revoke Elder Covenant", "Sacrificial rolling pins",
    },
    "season switchers": {
        "Festive biscuit", "Ghostly biscuit", "Lovesick biscuit", "Fool's biscuit", "Bunny biscuit",
    },
    # Pays 5% of the bank once, so it is worth most right before ascending.
    "one-time payouts": {"Chocolate egg"},
    "pools": {"toggle", "debug", "prestige", "prestigeDecor"},
}

# What is really earned, as a multiple of plain production and clicking, because golden cookies pay so much.
# One number each for owning 0, 1 and 2 of the upgrades that bring more of them. "Get lucky" makes effects last
# long enough to overlap, hence the jump. Clicking speed hardly matters. See tools/benchmark/measure_golden.py.
MORE_GOLDEN = ("Lucky day", "Serendipity")
GOLDEN_TIMES = {"without Get lucky": (2, 3.5, 6.5), "with Get lucky": (3.5, 6, 25)}
GOLDEN_UPGRADES = {
    "Lucky day": "golden cookies come twice as often",
    "Serendipity": "golden cookies come twice as often",
    "Get lucky": "golden cookie effects last long enough to overlap",
}

# Other upgrades whose worth isn't in the production formulas: words in their description,
# a guess at the extra income as a share of the current income, and why.
GUESSES = (
    ("Golden cookies appear", 0.04, "golden cookies come a little more often"),
    ("Golden cookies give", 0.03, "golden cookies give more"),
    ("Reindeer appear", 0.2, "reindeer come more often"),
    ("Reindeer give", 0.2, "reindeer give more"),
    ("Reindeer are", 0.01, "reindeer are easier to catch"),
    ("All buildings are", 0.01, "buildings get cheaper"),
    ("All upgrades are", 0.02, "upgrades get cheaper"),
    ("Unlocks", 0.1, "it unlocks something new"),
    ("", 0.01, "its effect isn't a plain production bonus"),
)

PRICE_STEP = 1.15  # each building costs this much more than the one before
GRANDMA = 1

TOKEN = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/|[()\[\]{},]""", re.DOTALL)
CREATE = re.compile(
    r"new Game\.(Upgrade)\(|Game\.(TieredUpgrade|SynergyUpgrade|GrandmaSynergy|NewUpgradeCookie"
    r"|NewUnshackleBuilding|NewUnshackleUpgradeTier)\("
)
NAME = r"'((?:\\.|[^'\\])*)'"
RULE = re.compile(
    rf"if \((?:this\.(kitten|pool=='cookie') && )?Game\.(Has|hasBuff)\({NAME}\)\)\s*(\w+)([*+/])=\s*([^;]+);"
)
OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    "+": operator.add, "*": operator.mul, "/": operator.truediv,
}
FUNCTIONS = {"Math.pow": math.pow, "Math.min": min, "Math.max": max, "Math.floor": math.floor}


@dataclass(frozen=True)
class Purchase:
    kind: str  # "building" or "upgrade"
    name: str
    index: int  # place in its section of the store when the game last saved, counting from 0
    price: int
    reason: str
    wait: bool  # True while it costs more than the bank holds
    section: str = "buildings"  # "buildings", "upgrades" or "research", which are separate boxes
    payback: float = 0.0  # seconds until it has earned its price back, golden cookies included
    income: float = 0.0  # cookies a second now, clicks included and golden cookies left out


@dataclass(frozen=True)
class Upgrade:
    id: int
    name: str
    text: str  # description, as written in the source
    base_price: float
    pool: str = ""
    tier: str = ""
    building: int | None = None
    partner: int | None = None  # the second building of a synergy
    power: str = ""  # percent added by a cookie, as a formula
    price_rule: str = ""  # formula that replaces the base price
    kitten: bool = False
    # What it takes to appear, where the source says so: a building, an upgrade, a season or "total baked".
    unlock: tuple[tuple[str, float], ...] = ()
    # What it does to a Recipe: (field, how, value), or ("each", building, factor). A text value is a formula.
    effects: tuple[tuple, ...] = ()


@dataclass(frozen=True)
class Rule:
    """One line such as: if (Game.Has('Lucky')) mult*=1.1;"""

    only: str
    name: str
    target: str
    operator: str
    value: str


@dataclass(frozen=True)
class Game:
    """Everything taken from main.js."""

    buildings: tuple[str, ...]
    base_prices: tuple[float, ...]
    upgrades: tuple[Upgrade, ...]
    eggs: tuple[str, ...]
    rules: dict[str, tuple[Rule, ...]]
    # For each building: the counts that open an upgrade, as (count, upgrade, what else it takes).
    openers: tuple[tuple[tuple[int, Upgrade, tuple], ...], ...]
    milestones: tuple[tuple[int, ...], ...]  # for each building: the counts that win an achievement
    free: tuple[tuple[str, int, int], ...]  # upgrades that come with buildings: (upgrade, building, how many)


@dataclass
class Recipe:
    """What a set of upgrades does, whatever the number of buildings."""

    each: list[float]  # cookies per second from one building, or a multiplier for cursors
    production: float = 1.0  # multiplies everything
    extra: float = 0.0  # cookies per second on top
    milk: float = 1.0  # strength of milk
    kittens: tuple[float, ...] = ()  # what each kitten makes of the milk
    heaven: float = 0.0  # share of the prestige bonus that is unlocked
    heaven_times: float = 1.0
    doubled: float = 1.0  # cursors and clicks
    finger: float = 0.0  # extra for each cursor and click, per other building
    finger_times: float = 1.0
    share: float = 0.0  # part of the production that a click gives
    click: float = 1.0  # multiplies clicks
    types: tuple = ()  # buildings with their own type of grandma, and what one grandma adds
    crowd: tuple = ()  # buildings that add to the base production of grandmas, and how much
    pairs: tuple = ()  # synergies, as (cheaper building, dearer building)

    def add(self, upgrade, values):
        for name, how, value in upgrade.effects:
            if name == "each":
                self.each = self.each.copy()
                self.each[how] *= value
                continue
            if isinstance(value, str):
                try:
                    value = evaluate(value, values)
                except (KeyError, SyntaxError):
                    continue
            setattr(self, name, OPERATORS[how](getattr(self, name), value))


class Offer(NamedTuple):
    """Something to buy now, alone or as the first step of a package."""

    kind: str
    name: str
    index: int
    section: str
    price: int  # to pay now
    total: float  # for the whole package
    gain: float  # extra income once all of it is bought
    note: str = ""  # why, if the gain is a guess
    opens: str = ""  # what a package leads to


# Reading main.js


@lru_cache(maxsize=512)
def syntax(formula):
    return ast.parse(formula.strip(), mode="eval").body


def evaluate(formula, values):
    """Work out a simple JavaScript sum. Anything not in values raises KeyError."""

    def walk(node):
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.BinOp):
            return OPERATORS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if name in FUNCTIONS:
                return FUNCTIONS[name](*map(walk, node.args))
            if callable(values.get(name)):
                return values[name](*map(walk, node.args))
        return values[ast.unparse(node)]

    return walk(syntax(formula))


def without_comments(source):
    return TOKEN.sub(lambda m: "" if m[0].startswith(("//", "/*")) else m[0], source)


def split_arguments(source, start):
    """Split what follows an opening bracket at its commas. Returns (parts, end position)."""
    parts, depth, begin = [], 0, start
    for token in TOKEN.finditer(source, start):
        mark = token[0]
        if mark in "([{":
            depth += 1
        elif mark in ")]}":
            if depth == 0:
                return [*parts, source[begin : token.start()].strip()], token.end()
            depth -= 1
        elif mark == "," and depth == 0:
            parts.append(source[begin : token.start()].strip())
            begin = token.end()
    raise ValueError("Unfinished brackets in main.js")


def literal(text):
    """The value of a quoted string, or None if it is anything more than that."""
    if re.fullmatch(NAME, text, re.DOTALL):
        return re.sub(r"\\(.)", r"\1", text[1:-1])
    return None


def read_rules(source, start):
    """The Game.Has lines of the function that begins at some text."""
    brace = source.index("{", source.index(start))
    parts, _ = split_arguments(source, brace + 1)
    body = without_comments(",".join(parts))
    return tuple(
        Rule(only, ("buff " if check == "hasBuff" else "") + name.replace("\\", ""), target, sign, value)
        for only, check, name, target, sign, value in RULE.findall(body)
    )


def read_list(source, name):
    found = re.search(rf"{re.escape(name)}=\[(.*?)\];", source)
    return tuple(n.replace("\\", "") for n in re.findall(NAME, found[1]))


def read_buildings(source):
    """Names and starting prices, following the constructor Game.Object."""
    names, prices = [], []
    for match in re.finditer(r"new Game\.Object\(", source):
        arguments, _ = split_arguments(source, match.end())
        n = len(names)
        names.append(literal(arguments[0]))
        if n == 0:
            prices.append(float(arguments[6]))
            continue
        price = (n + 9 + (0 if n < 5 else math.pow(n - 5, 1.75) * 5)) * math.pow(10, n) * max(1, n - 14)
        price = round_to_two_digits(price)
        for start, factor in ((16, 10), (17, 10), (18, 10), (19, 20)):
            price *= factor if n >= start else 1
        prices.append(price)
    return tuple(names), tuple(prices)


def read_values(section):
    """Numbers and one-line functions that upgrade prices refer to."""
    values = {"Game.seasonTriggerBasePrice": 0.0}
    for name, value in re.findall(r"(?:var )?([\w.]+)=(\d+);", section):
        values[name] = float(value)
    for name, argument, body in re.findall(r"var (\w+)=function\((\w+)\)\{return ([^;]*);\};", section):
        values[name] = lambda x, a=argument, b=body: evaluate(b, {**values, a: x})
    return values


def read_upgrades(source, buildings, base_prices):
    """Every upgrade in the order the game creates them, which is how the save numbers them."""
    tiers = {
        tier: (float(unlock), float(price))
        for tier, unlock, price in re.findall(
            r"'?(\w+)'?:\{name:'[^']+',unlock:(-?\d+),.*?price:\s*(\d+)\}", source)
    }
    keys = dict(re.findall(r"'(synergy\d)':\{.*?req:'([^']+)'", source))
    section = without_comments(source[source.index("//define upgrades") : source.index("//end of upgrades")])
    values = read_values(section)
    values["Game.Tiers['fortune'].price"] = tiers["fortune"][1]
    cursor_unlocks = {
        name.replace("\\", ""): float(count)
        for count, names in re.findall(r"if \(this\.amount>=(\d+)\) Game\.Unlock\((.*?)\);", source)
        for name in re.findall(NAME, names)
    }
    creations = []
    for match in CREATE.finditer(section):
        arguments, end = split_arguments(section, match.end())
        kind = match[1] or match[2]
        if kind == "Upgrade" and literal(arguments[0]) is None:
            continue  # inside one of the helper functions
        creations.append((kind, arguments, match.start(), end))

    upgrades = []
    for n, (kind, arguments, _, end) in enumerate(creations):
        after = section[end : creations[n + 1][2] if n + 1 < len(creations) else None]
        details = {"name": literal(arguments[0]), "text": arguments[1] if len(arguments) > 1 else ""}
        price = math.nan  # heavenly upgrades aren't bought with cookies, so theirs may stay unknown
        if kind == "Upgrade":
            try:
                price = evaluate(arguments[2], values)
            except (KeyError, SyntaxError):
                pass
            if details["name"] in cursor_unlocks:
                details["unlock"] = (("Cursor", cursor_unlocks[details["name"]]),)
        elif kind == "TieredUpgrade":
            building = buildings.index(literal(arguments[2]))
            tier = literal(arguments[3]) or arguments[3]
            price = base_prices[building] * tiers[tier][1]
            details |= {"building": building, "tier": tier}
            if tiers[tier][0] > 0:
                details["unlock"] = ((buildings[building], tiers[tier][0]),)
        elif kind == "GrandmaSynergy":
            building = buildings.index(literal(arguments[2]))
            price = base_prices[building] * tiers["2"][1]
            details |= {"building": building, "tier": "grandma", "unlock": ((buildings[building], 15), ("Grandma", 1))}
        elif kind == "SynergyUpgrade":
            tier = literal(arguments[4])
            low, high = sorted((buildings.index(literal(a)) for a in arguments[2:4]), key=base_prices.__getitem__)
            price = (base_prices[low] * 10 + base_prices[high]) * tiers[tier][1]
            details |= {
                "building": low, "partner": high, "tier": tier,
                "unlock": (*((buildings[b], tiers[tier][0]) for b in (low, high)), (keys[tier], 1)),
            }
        elif kind == "NewUpgradeCookie":
            fields, _ = split_arguments(arguments[0], 1)
            cookie = {k.strip(): v.strip() for k, _, v in (f.partition(":") for f in fields)}
            price = evaluate(cookie["price"], values)
            power = re.sub(r"\(App\?(\w+):\w+\)", r"\1", cookie["power"])  # App means the Steam version
            details |= {"name": literal(cookie["name"]), "power": power, "pool": "cookie"}
            if "locked" not in cookie:
                # "Game.last.name" is the upgrade created just before this one.
                needs = [literal(cookie[k]) or upgrades[-1]["name"] for k in ("require", "season") if k in cookie]
                details["unlock"] = (("total baked", price / 20), *((need, 1) for need in needs))
        else:
            details |= {"name": f"Unshackled {arguments[0]}", "pool": "prestige"}

        for not_steam, pool in re.findall(r"(if \(!App\) )?Game\.last\.pool='(\w+)'", after):
            if not not_steam:
                details["pool"] = pool
        rule = re.search(r"Game\.last\.priceFunc=function\(\w*\)\{return ([^;]*);\}", after)
        if rule:
            details["price_rule"] = rule[1]
        elif "Game.last.priceFunc=dragonDropUpgradeCost" in after:
            details["price_rule"] = "Game.unbuffedCps*60*30"
        if "Game.MakeTiered(Game.last,'fortune'" in after:
            details["tier"] = "fortune"
        details["kitten"] = "Game.last.kitten=1" in after
        upgrades.append({"id": n, "base_price": price, **details})

    shared = {name: "me.basePrice*Game.cookiesPs*60" for name in read_list(source, "var gardenDrops")}
    for group, formula in re.findall(
        r"Game\.Upgrades\[Game\.(\w+)\[i\]\]\.priceFunc=function\(\)\{return ([^;]*);\}", source):
        shared |= dict.fromkeys(read_list(source, f"Game.{group}"), formula)
    return tuple(Upgrade(**{**u, "price_rule": shared.get(u["name"], u.get("price_rule", ""))}) for u in upgrades)


def number_or_formula(text):
    """A plain number where possible. Formulas that depend on the state are worked out later."""
    try:
        return evaluate(text, {})
    except KeyError:
        return text


def read_effects(upgrade, rules, buildings, fingers):
    """What one upgrade does to a Recipe."""
    effects = []
    building, partner = upgrade.building, upgrade.partner
    if upgrade.power:
        effects.append(("production", "*", number_or_formula(f"1+({upgrade.power})/100")))
    if upgrade.tier == "grandma":
        effects += [("each", GRANDMA, 2), ("types", "+", ((building, 0.01 / (building - 1)),))]
    elif partner is not None:
        effects.append(("pairs", "+", ((building, partner),)))
    elif building is not None:
        effects.append(("each", building, 1.07 if upgrade.tier == "fortune" else 2))
    if upgrade.name in fingers:
        effects.append(("doubled", "*", 2))
    if upgrade.name == '"egg"':
        effects.append(("extra", "+", 9))
    for group in ("production", "prestige", "grandma", "click"):
        effects += [read_effect(group, rule, buildings) for rule in rules[group] if rule.name == upgrade.name]
    return tuple(effects)


def read_effect(group, rule, buildings):
    """Turn one Game.Has line into a change to a Recipe."""
    if rule.target == "catMult":
        return "kittens", "+", (evaluate(rule.value, {"Game.milkProgress": 1, "milkMult": 1}) - 1,)
    if group == "prestige":
        return "heaven" if rule.operator == "+" else "heaven_times", rule.operator, float(rule.value)
    if group == "grandma" and rule.target == "mult":
        return "each", GRANDMA, float(rule.value)
    if group == "grandma":
        building = next(i for i, name in enumerate(buildings) if f"'{name}'" in rule.value)
        one = {f"Game.Objects['{buildings[building]}'].amount": 1}
        return "crowd", "+", ((building, evaluate(rule.value, one)),)
    if group == "click" and rule.target == "add":
        if "Game.cookiesPs" in rule.value:
            return "share", "+", evaluate(rule.value, {"Game.cookiesPs": 1})
        return "finger" if rule.operator == "+" else "finger_times", rule.operator, float(rule.value)
    field_name = {"milkMult": "milk"}.get(rule.target, "click" if group == "click" else "production")
    return field_name, rule.operator, number_or_formula(rule.value)


def read_openers(buildings, upgrades):
    """The counts of each building that open an upgrade."""
    openers = [[] for _ in buildings]
    for upgrade in upgrades:
        for name, count in upgrade.unlock:
            # Only buying the building itself opens its type of grandma, not buying a grandma.
            if name in buildings and not (upgrade.tier == "grandma" and name == "Grandma"):
                others = tuple(need for need in upgrade.unlock if need[0] != name)
                openers[buildings.index(name)].append((int(count), upgrade, others))
    return tuple(tuple(sorted(each, key=lambda opener: opener[0])) for each in openers)


def read_milestones(source, buildings):
    """The counts of each building that win an achievement. Cursors have their own."""
    cursors = re.findall(r"if \(this\.amount>=(\d+)\) Game\.Win\(", source)
    others = re.findall(r"achievUnlock:(\d+)", source)
    return tuple(tuple(map(int, others if i else cursors)) for i in range(len(buildings)))


def read_free(source, buildings):
    """Upgrades that come with buildings. Those don't make the next ones dearer."""
    lines = re.findall(rf"if \(Game\.Has\({NAME}\)\) Game\.Objects\[{NAME}\]\.free=(\d+);", source)
    return tuple((upgrade, buildings.index(building), int(count)) for upgrade, building, count in lines)


@lru_cache(maxsize=2)
def load_game(source_path=None) -> Game:
    """Read main.js once and keep the result in memory."""
    path = Path(source_path) if source_path else find_art().parent / "main.js"
    source = path.read_text(encoding="utf-8")
    buildings, base_prices = read_buildings(source)
    fingers = re.findall(NAME, re.search(r"Game\.ComputeCps\(0\.1,(.*?),add\)", source)[1])
    rules = {
        "production": read_rules(source, "Game.CalculateGains=function"),
        "prestige": read_rules(source, "Game.GetHeavenlyMultiplier=function"),
        "grandma": read_rules(source, "bg:'grandmaBackground.png'"),
        "click": read_rules(source, "Game.mouseCps=function"),
        "building price": read_rules(source, "Game.modifyBuildingPrice=function"),
        "upgrade price": read_rules(source, "Game.Upgrade.prototype.getPrice=function"),
    }
    upgrades = tuple(
        replace(upgrade, effects=read_effects(upgrade, rules, buildings, fingers))
        for upgrade in read_upgrades(source, buildings, base_prices)
    )
    return Game(
        buildings=buildings,
        base_prices=base_prices,
        upgrades=upgrades,
        eggs=read_list(source, "Game.easterEggs"),
        rules=rules,
        openers=read_openers(buildings, upgrades),
        milestones=read_milestones(source, buildings),
        free=read_free(source, buildings),
    )


# Playing it out


class Bakery:
    """What the game would produce and charge with some buildings and upgrades."""

    def __init__(self, game, state, now):
        self.game = game
        self.state = state
        missing = [0] * (len(game.buildings) - len(state.buildings))
        self.amounts = [b.owned for b in state.buildings] + missing
        levels = [b.level for b in state.buildings] + missing
        owned = [game.upgrades[i] for i in state.upgrades_bought if i < len(game.upgrades)]
        self.prestige = state.prestige
        if state.ascension_mode == 1:  # a "Born again" run, in which none of these count
            owned = [upgrade for upgrade in owned if upgrade.pool != "prestige" and upgrade.tier != "fortune"]
            levels, self.prestige = [0] * len(levels), 0
        self.has = {upgrade.name for upgrade in owned}
        self.free = [0] * len(self.amounts)
        for upgrade, building, count in game.free:
            self.free[building] += count if upgrade in self.has else 0
        self.values = self.numbers(now)
        self.recipe = Recipe([(base_cps(i) if i else 1.0) * (1 + level * 0.01) for i, level in enumerate(levels)])
        for upgrade in owned:
            self.recipe.add(upgrade, self.values)
        running = [buff for buff in state.buffs if buff.ends_at > now]
        self.boost = math.prod(map(times_production, running))
        active = self.has | {f"buff {buff.name}" for buff in running}
        self.discounts = {
            group: [(rule.only, OPERATORS[rule.operator], evaluate(rule.value, self.values))
                    for rule in game.rules[group] if rule.name in active]
            for group in ("building price", "upgrade price")
        }
        self.fortunes = {upgrade.building for upgrade in owned if upgrade.tier == "fortune"}
        self.scale = 1.0
        # Whatever the formulas leave out shows up as a difference from the saved CpS.
        modelled = self.cps()
        if modelled > 0 and state.cps > 0 and not state.cps_is_estimate:
            self.scale = state.cps / modelled

    def numbers(self, now):
        """What the game's formulas refer to."""
        amounts = {f"Game.Objects['{n}'].amount": a for n, a in zip(self.game.buildings, self.amounts)}
        return amounts | {
            "Game.santaLevel": self.state.santa_level,
            "Game.GetHowManyEggs()": sum(egg in self.has for egg in self.game.eggs),
            "heartPower": 3 if "Starlove" in self.has else 2,
            "years": (now - 1375920000) // (365 * 86400),  # since 8 August 2013
        }

    def recipe_with(self, *upgrades):
        """The recipe if some more upgrades were owned."""
        recipe = copy.copy(self.recipe)
        for upgrade in upgrades:
            recipe.add(upgrade, self.values)
        return recipe

    def by_building(self, recipe=None, amounts=None):
        """Cookies per second from all buildings of each kind, before what multiplies everything."""
        recipe, amounts = recipe or self.recipe, amounts or self.amounts
        each = recipe.each.copy()
        each[0] *= 0.1 * recipe.doubled + finger_bonus(recipe, amounts)
        for building, cookies in recipe.crowd:
            each[GRANDMA] += recipe.each[GRANDMA] * cookies * amounts[building]
        for building, bonus in recipe.types:
            each[building] *= 1 + bonus * amounts[GRANDMA]
        for cheaper, dearer in recipe.pairs:
            each[cheaper] *= 1 + 0.05 * amounts[dearer]
            each[dearer] *= 1 + 0.001 * amounts[cheaper]
        return list(map(operator.mul, amounts, each))

    def cps(self, recipe=None, amounts=None, new_achievements=0):
        """Cookies per second without golden cookie effects."""
        recipe = recipe or self.recipe
        total = sum(self.by_building(recipe, amounts)) + recipe.extra
        milk = (self.state.achievements + new_achievements) / 25 * recipe.milk
        for kitten in recipe.kittens:
            total *= 1 + milk * kitten
        prestige = 1 + self.prestige * 0.01 * recipe.heaven * recipe.heaven_times
        return total * recipe.production * prestige * self.scale

    def per_click(self, cps, recipe=None, amounts=None):
        """Cookies from one click on the big cookie."""
        recipe = recipe or self.recipe
        return (recipe.doubled + finger_bonus(recipe, amounts or self.amounts) + recipe.share * cps) * recipe.click

    def income(self, clicks_per_second, recipe=None, amounts=None, new_achievements=0):
        """Production and clicking together, without golden cookies."""
        cps = self.cps(recipe, amounts, new_achievements)
        return cps + clicks_per_second * self.per_click(cps, recipe, amounts)

    def building_price(self, index, count=1):
        """What the next few of a building cost together. Free ones don't count towards the price."""
        paid = self.amounts[index] - self.free[index]
        price = self.game.base_prices[index] * sum(math.pow(PRICE_STEP, max(0, paid + n)) for n in range(count))
        for _, change, value in self.discounts["building price"]:
            price = change(price, value)
        if index in self.fortunes:
            price *= 0.93
        return math.ceil(price)

    def upgrade_price(self, upgrade, cps):
        price = upgrade.base_price
        if upgrade.price_rule:
            # Some prices follow the income of the moment, running effects included.
            values = self.values | {"me.basePrice": price, "Game.cookiesPs": cps * self.boost, "Game.unbuffedCps": cps}
            price = evaluate(upgrade.price_rule, values)
        elif upgrade.partner is not None and "Chimera" in self.has:
            price *= 0.98
        kind = "kitten" if upgrade.kitten else "pool=='cookie'" if upgrade.pool == "cookie" else ""
        for only, change, value in self.discounts["upgrade price"]:
            if only in ("", kind):
                price = change(price, value)
        return math.ceil(price)

    def achievements_for(self, index, amount):
        """How many achievements owning this many would win. Later runs mostly have them already."""
        if self.state.prestige:
            return 0
        return sum(self.amounts[index] < count <= amount for count in self.game.milestones[index])

    def next_opening(self, index):
        """The next count of a building that opens something, and the upgrades it opens."""
        found, opened = 0, []
        for count, upgrade, others in self.game.openers[index]:
            if count <= self.amounts[index] or upgrade.id in self.state.upgrades_unlocked:
                continue
            if found and count > found:
                break
            if all(self.meets(name, amount) for name, amount in others):
                found = count
                opened.append(upgrade)
        return found, opened

    def meets(self, name, amount):
        if name in self.game.buildings:
            return self.amounts[self.game.buildings.index(name)] >= amount
        return name in self.has


def times_production(buff):
    """What an effect multiplies production by while it runs."""
    if buff.name == "Building debuff":
        return 1 / buff.power
    if buff.name == "Cursed finger":
        return 0
    boosts = buff.name in ("Frenzy", "Elder frenzy", "Clot", "Dragon Harvest", "Building buff", "Sugar frenzy")
    return buff.power if boosts or buff.name.startswith("Loan ") else 1


def finger_bonus(recipe, amounts):
    """Extra cookies per cursor and click from Thousand fingers and its successors."""
    return recipe.finger * recipe.finger_times * (sum(amounts) - amounts[0])


def golden_times(state, has):
    """How many times the plain income is really earned, thanks to golden cookies."""
    if not state.golden_clicks or "Golden switch [off]" in has:
        return 1
    numbers = GOLDEN_TIMES["with Get lucky" if "Get lucky" in has else "without Get lucky"]
    return numbers[sum(name in has for name in MORE_GOLDEN)]


def is_excluded(upgrade):
    return upgrade.pool in EXCLUDED["pools"] or any(
        upgrade.name in names for group, names in EXCLUDED.items() if group != "pools")


def store_shelves(game, state, bakery):
    """The upgrades on offer as (price, upgrade), sorted like the store, for each of its boxes."""
    cps = bakery.cps()
    shelves = {"upgrades": [], "research": []}
    for number in sorted(state.upgrades_unlocked - state.upgrades_bought):
        if number >= len(game.upgrades):
            continue
        upgrade = game.upgrades[number]
        vaulted = number in state.vaulted and "Inspired checklist" in bakery.has
        if upgrade.pool in EXCLUDED["pools"] or vaulted:
            continue  # shown in a box of their own, or not at all
        shelves["research" if upgrade.pool == "tech" else "upgrades"].append(
            (bakery.upgrade_price(upgrade, cps), upgrade))
    for shelf in shelves.values():
        shelf.sort(key=lambda item: item[0])
    return shelves


def guess(upgrade, state, has):
    """The worth of an upgrade the formulas don't cover, as a share of the income, and why."""
    if upgrade.name in GOLDEN_UPGRADES:
        times = golden_times(state, has | {upgrade.name}) / golden_times(state, has)
        return times - 1, GOLDEN_UPGRADES[upgrade.name]
    share, why = next((share, why) for words, share, why in GUESSES if words in upgrade.text)
    if "Reindeer" in upgrade.text and state.season != "christmas":
        share = 0
    return share, why


def duration(seconds):
    for size, unit in ((86400, "days"), (3600, "h"), (60, "min")):
        if seconds >= size:
            return f"{seconds / size:.1f} {unit}"
    return f"{seconds:.0f} s" if seconds >= 1 else "under a second"


def building_offers(bakery, clicks_per_second, income, allow):
    """One more of each building, and enough of each to open its next upgrade."""
    cps = bakery.cps()

    def allowed(upgrade, price):
        purchase = Purchase("upgrade", upgrade.name, 0, price, "", True, "upgrades", income=income)
        return not is_excluded(upgrade) and allow(purchase)

    def gain(index, count, opened=()):
        amounts = bakery.amounts.copy()
        amounts[index] += count
        recipe = bakery.recipe_with(*opened) if opened else None
        won = bakery.achievements_for(index, amounts[index])
        return bakery.income(clicks_per_second, recipe, amounts, won) - income

    for index, name in enumerate(bakery.game.buildings):
        price = bakery.building_price(index)
        yield Offer("building", name, index, "buildings", price, price, gain(index, 1))
        target, upgrades = bakery.next_opening(index)
        prices = {upgrade: bakery.upgrade_price(upgrade, cps) for upgrade in upgrades}
        opened = [upgrade for upgrade in upgrades if allowed(upgrade, prices[upgrade])]
        if opened:
            count = target - bakery.amounts[index]
            total = bakery.building_price(index, count) + sum(prices[upgrade] for upgrade in opened)
            names = " and ".join(f'"{upgrade.name}"' for upgrade in opened)
            opens = f"opens {names}" if count == 1 else f"{count} more open {names}"
            yield Offer("building", name, index, "buildings", price, total, gain(index, count, opened), opens=opens)


def upgrade_offers(bakery, clicks_per_second, income):
    """Every upgrade in the store that isn't excluded."""
    state = bakery.state
    for section, shelf in store_shelves(bakery.game, state, bakery).items():
        for index, (price, upgrade) in enumerate(shelf):
            if is_excluded(upgrade):
                continue
            if upgrade.effects:
                gain, why = bakery.income(clicks_per_second, bakery.recipe_with(upgrade)) - income, ""
            else:
                share, why = guess(upgrade, state, bakery.has)
                gain = share * income
            yield Offer("upgrade", upgrade.name, index, section, price, price, gain, why)


def explain(offer, payback):
    """The reason for a purchase, in words for the player."""
    when = duration(payback)
    if offer.opens:
        return f"{offer.opens}. Together they pay off in {when}"
    gain = f"{offer.gain:,.1f}" if offer.gain < 100 else short(offer.gain)
    if offer.note:
        return f"a guess: {offer.note}"
    return f"adds {gain} a second. Pays off in {when}"


def anything(purchase):
    return True


def worthwhile(state, clicks_per_second, source_path, allow):
    """Everything that would add something and is allowed, as (rank, purchase). The lowest rank is the best."""
    bakery = Bakery(load_game(source_path), state, time.time())
    income = bakery.income(clicks_per_second)
    golden = golden_times(state, bakery.has)
    offers = (*building_offers(bakery, clicks_per_second, income, allow),
              *upgrade_offers(bakery, clicks_per_second, income))
    for offer in offers:
        if offer.gain <= 0:
            continue
        payback = offer.total / offer.gain
        # Without any income there is no telling how long a wait would be, so the cheapest comes first.
        rank = (offer.total / income + payback if income > 0 else math.inf, offer.price)
        payback /= golden
        purchase = Purchase(offer.kind, offer.name, offer.index, offer.price, explain(offer, payback),
                            offer.price > state.cookies, offer.section, payback, income)
        if allow(purchase):
            yield rank, purchase


def choose(state, clicks_per_second, source_path=None, allow=anything) -> Purchase | None:
    """Pick the purchase that pays off fastest, even if the bank can't cover it yet.

    `allow` can turn down purchases the player doesn't want.
    """
    options = worthwhile(state, clicks_per_second, source_path, allow)
    best = min(options, key=lambda option: option[0], default=None)
    return best and best[1]


def gifts_waiting(state, clicks_per_second, source_path=None, allow=anything) -> bool:
    """Whether one of Santa's gifts is worth buying before his next level, which triples the price of them all."""
    gifts = {upgrade.name for upgrade in load_game(source_path).upgrades if "Game.santaLevel" in upgrade.price_rule}
    return any(purchase.name in gifts for _, purchase in worthwhile(state, clicks_per_second, source_path, allow))
