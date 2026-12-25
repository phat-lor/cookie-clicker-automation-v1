"""Play many simulated games with the earlier and the current buying rule and compare the times.

    uv run python tools/benchmark/compare.py
    uv run python tools/benchmark/compare.py --seeds 12 --clicks 10 --season none --lucky-bank
    uv run python tools/benchmark/compare.py --from save      carry on from the player's save, which is only read
    uv run python tools/benchmark/compare.py --from second    a second run, with 365 prestige levels

Both rules get the same luck in every game, so the change is measured game by game.
"""

import argparse
import math
import os
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import earlier_rule
from simulation import GOALS, PURCHASE_GAP, Facts, Simulation

from cookie_clicker_automation_v1 import coach, strategy
from cookie_clicker_automation_v1.art import find_art, find_save
from cookie_clicker_automation_v1.state import GameState, load_state

RULES = {
    "before": earlier_rule.choose,
    "now": lambda state, clicks: strategy.choose(state, clicks, allow=lambda p: p.section != "research"),
}
# What the first ascension usually buys.
HEAVENLY = ("Legacy", "Heavenly cookies", "How to bake your dragon", "Tin of british tea biscuits", "Box of macarons",
            "Box of brand biscuits", "Heavenly luck")
facts = None


def starting_point(name):
    if name == "save":
        return load_state(find_save(find_art()))
    if name == "second":
        owned = frozenset(u.id for u in strategy.load_game().upgrades if u.name in HEAVENLY)
        golden = frozenset(u.id for u in strategy.load_game().upgrades if u.name in strategy.GOLDEN_UPGRADES)
        return GameState(prestige=365, achievements=100, golden_clicks=300, upgrades_bought=owned,
                         upgrades_unlocked=owned | golden)
    return GameState()


def lucky_bank(game, target):
    """What the bot keeps back when "Lucky bank" is on."""
    return coach.lucky_reserve(replace(game.state, cps=game.cps), target.payback)


def play(job):
    """The seconds one game took to each goal."""
    global facts
    facts = facts or Facts()
    rule, clicks, seed, season, start, options = job
    goals = [goal for goal in GOALS if goal > start.total_baked]
    reserve = lucky_bank if options.lucky_bank else None
    game = Simulation(facts, RULES[rule], clicks, seed, season, goals, options.gap, reserve, start=start,
                      gifts_first=options.gifts_first)
    game.play()
    return [game.times.get(goal, math.nan) for goal in goals]


def spread(times):
    hours = [seconds / 3600 for seconds in times]
    return f"{statistics.mean(hours):6.2f} h ± {statistics.stdev(hours):4.2f}"


def change(before, now):
    """Average change in time, how sure that is, and in how many games the time was shorter."""
    logs = [math.log(b / a) for a, b in zip(before, now)]
    average = 100 * (math.exp(statistics.mean(logs)) - 1)
    error = 100 * statistics.stdev(logs) / math.sqrt(len(logs))
    return f"{average:+6.1f}% ± {error:3.1f}   {sum(log < 0 for log in logs):3} of {len(logs)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seeds", type=int, default=48, help="games for each rule and speed")
    parser.add_argument("--clicks", type=float, nargs="+", default=[5, 10, 40], help="clicks per second")
    parser.add_argument("--season", choices=("christmas", "none", "both"), default="both")
    parser.add_argument("--lucky-bank", action="store_true", help='play with the "Lucky bank" setting on')
    parser.add_argument("--gifts-first", action="store_true", help="let Santa wait until his gifts are bought")
    parser.add_argument("--from", dest="start", choices=("scratch", "save", "second"), default="scratch")
    parser.add_argument("--gap", type=float, default=PURCHASE_GAP, help="seconds between purchases")
    parser.add_argument("--jobs", type=int, default=4, help="processes at once")
    options = parser.parse_args()
    os.nice(10)
    start = starting_point(options.start)
    goals = [goal for goal in GOALS if goal > start.total_baked]
    if start.total_baked:
        print(f"Starting with {start.total_baked:.3g} cookies baked.")
    with ProcessPoolExecutor(options.jobs) as pool:
        for season in ("christmas", "none") if options.season == "both" else (options.season,):
            print(f"\n{'Christmas' if season == 'christmas' else 'Ordinary days'}, {options.seeds} games each. "
                  "Average ± spread between games, then the change ± its error, and how many games got faster.")
            for clicks in options.clicks:
                jobs = [(rule, clicks, seed, "" if season == "none" else season, start, options)
                        for rule in RULES for seed in range(options.seeds)]
                times = list(pool.map(play, jobs, chunksize=2))
                before, now = times[: options.seeds], times[options.seeds:]
                for column, goal in enumerate(goals):
                    a, b = ([game[column] for game in games] for games in (before, now))
                    print(f"{clicks:4g} clicks/s  {goal:8.3g} baked  before {spread(a)}  now {spread(b)}  {change(a, b)}",
                          flush=True)


if __name__ == "__main__":
    main()
