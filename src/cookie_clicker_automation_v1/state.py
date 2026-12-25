"""Read the game's save file. Nothing here ever writes to it."""

import base64
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

FPS = 30  # the game counts buff time in frames

# The save stores buffs as numbers. These are the game's names for them, in order.
BUFFS = (
    "Frenzy", "Elder frenzy", "Clot", "Dragon Harvest", "Everything must go", "Cursed finger",
    "Click frenzy", "Dragonflight", "Cookie storm", "Building buff", "Building debuff", "Sugar blessing",
    "Haggler's luck", "Haggler's misery", "Crafty pixies", "Nasty goblins", "Magic adept", "Magic inept",
    "Devastation", "Sugar frenzy", "Loan 1", "Loan 1 (interest)", "Loan 2", "Loan 2 (interest)",
    "Loan 3", "Loan 3 (interest)", "Gifted out",
)

# Achievements without milk: the shadow ones, and four from dungeons that never came. Saves rely on these numbers, so
# the game never changes them.
SHADOW = {70, 78, 93, 94, 95, 96, 97, 98, 99, 104, 159, 160, 207, 262, 271, 324, 367, 397, 463, 491, 597}


class SaveError(Exception):
    """The save is missing, half-written or not a Cookie Clicker save. Try again shortly."""


@dataclass(frozen=True)
class Building:
    owned: int = 0
    level: int = 0


@dataclass(frozen=True)
class Buff:
    name: str
    ends_at: float  # Unix time
    power: float = 1.0


@dataclass(frozen=True)
class GameState:
    """One moment of the game. Upgrades are the game's own id numbers."""

    cookies: float = 0.0  # in the bank
    total_baked: float = 0.0  # since the last ascension
    cps: float = 0.0  # without golden cookie effects
    cps_is_estimate: bool = False
    buildings: tuple[Building, ...] = ()  # in store order, Cursor first
    upgrades_unlocked: frozenset[int] = frozenset()  # includes the bought ones
    upgrades_bought: frozenset[int] = frozenset()
    vaulted: frozenset[int] = frozenset()  # upgrades the player set aside
    season: str = ""  # such as "christmas", or "" for none
    santa_level: int = 0
    golden_clicks: int = 0
    big_cookie_clicks: int = 0
    achievements: int = 0  # the ones that give milk
    prestige: float = 0.0
    buffs: tuple[Buff, ...] = field(default=())
    saved_at: float = 0.0  # Unix time
    lumps: float = 0.0  # sugar lumps in hand
    ascension_mode: int = 0  # 1 is a "Born again" challenge run
    run_started: float = 0.0  # Unix time
    dragon_level: int = 0
    wrinklers: int = 0  # feeding right now
    wrinklers_popped: int = 0
    in_wrinklers: float = 0.0  # cookies they hold
    season_uses: int = 0  # season changes bought in this run
    permanent_slots: tuple[int, ...] = ()  # upgrade ids, -1 for an empty slot


def round_to_two_digits(value):
    """Tidy a number up the way the game does for prices and production."""
    digits = 10 ** math.ceil(math.log(math.ceil(value)) / math.log(10)) / 100
    return math.floor(value / digits + 0.5) * digits


def base_cps(index):
    """Cookies per second from one building with no upgrades."""
    if index == 0:
        return 0.1
    return round_to_two_digits(math.ceil(index ** (index * 0.5 + 2) * 10) / 10)


def number(text):
    value = float(text or 0)
    if math.isnan(value):
        raise ValueError("not a number")
    return value


def decode(text):
    """Turn the file's contents into the game's list of save sections."""
    body, end, _ = unquote(text.strip()).partition("!END!")
    if not end:
        raise ValueError("it has no end marker")
    return base64.b64decode(body, validate=True).decode("utf-8").split("|")


def read_buildings(section):
    rows = [row.split(",") for row in section.split(";") if row]
    return tuple(Building(int(row[0]), int(row[3] or 0)) for row in rows)


def read_buffs(section, saved_at):
    buffs = []
    for row in filter(None, section.split(";")):
        kind, _, frames, *powers = row.split(",")
        name = BUFFS[int(kind)] if int(kind) < len(BUFFS) else f"Buff {kind}"
        buffs.append(Buff(name, saved_at + number(frames) / FPS, number(powers[0]) if powers else 1.0))
    return tuple(buffs)


def parse(text):
    sections = decode(text)
    saved_at = int(sections[2].split(";")[2]) / 1000
    misc = sections[4].split(";")
    buildings = read_buildings(sections[5])
    flags = sections[6]
    if not buildings or not flags or set(flags + sections[7]) - {"0", "1"}:
        raise ValueError("its buildings or upgrades are unreadable")
    # The game saves the highest CpS of this run, which is the current one unless something was sold.
    cps = number(misc[51])
    estimate = cps <= 0
    if estimate:
        cps = sum(b.owned * base_cps(i) for i, b in enumerate(buildings))
    return GameState(
        cookies=number(misc[0]),
        total_baked=number(misc[1]),
        cps=cps,
        cps_is_estimate=estimate,
        buildings=buildings,
        upgrades_unlocked=frozenset(i for i, flag in enumerate(flags[0::2]) if flag == "1"),
        upgrades_bought=frozenset(i for i, flag in enumerate(flags[1::2]) if flag == "1"),
        vaulted=frozenset(int(i) for i in misc[47].split(",") if i),
        season=misc[22],
        santa_level=int(misc[18]),
        golden_clicks=int(misc[3]),
        big_cookie_clicks=int(misc[2]),
        achievements=sum(flag == "1" and i not in SHADOW for i, flag in enumerate(sections[7])),
        prestige=number(misc[25]),
        buffs=read_buffs(sections[8], saved_at),
        saved_at=saved_at,
        lumps=max(0.0, number(misc[42])),
        ascension_mode=int(misc[29] or 0),
        run_started=int(sections[2].split(";")[0]) / 1000,
        dragon_level=int(misc[35] or 0),
        wrinklers=int(misc[24] or 0),
        wrinklers_popped=int(misc[17] or 0),
        in_wrinklers=number(misc[23]) + number(misc[41]),
        season_uses=int(misc[21] or 0),
        permanent_slots=tuple(int(slot or -1) for slot in misc[30:35]),
    )


def mod_is_off(save_path, name) -> bool:
    """Whether the game's own list of mods has this one switched off, as it does after "Restart without mods"."""
    try:
        listed = re.search(r"META:([^;|]*)", "|".join(decode(Path(save_path).read_text(encoding="ascii"))))
    except (OSError, ValueError):
        return False
    return bool(listed) and f"*{name}" in listed[1].split(",")


def load_state(save_path) -> GameState:
    """Read the save. Raises SaveError if it can't be used right now."""
    try:
        return parse(Path(save_path).read_text(encoding="ascii"))
    except OSError as problem:
        raise SaveError(f"Can't read the save: {problem}") from problem
    except (ValueError, IndexError) as problem:
        raise SaveError(f"The save at {save_path} is damaged or half-written: {problem}") from problem
