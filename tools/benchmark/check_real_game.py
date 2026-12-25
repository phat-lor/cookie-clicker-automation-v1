"""Check the simulation against the installed game's own code, sped up in a throwaway headless browser.

    uv run python tools/benchmark/check_real_game.py                 # no luck: the same purchases, second by second
    uv run python tools/benchmark/check_real_game.py --games 24      # with golden cookies: average times

It needs Chromium, never touches the player's save, and closes every browser it opens.
"""

import argparse
import json
import math
import os
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from compare import RULES
from simulation import GOALS, PURCHASE_GAP, Facts, Simulation

from cookie_clicker_automation_v1.state import Building, GameState
from cookie_clicker_automation_v1.strategy import Bakery

sys.path.append(str(Path(__file__).parents[2] / "tests"))
from real_game import RealGame

DRIVER = Path(__file__).with_name("real_play.js").read_text(encoding="utf-8")


def play_real(job):
    """Play one game with the real code. Returns its times, purchases and worst CpS error."""
    facts, rule, clicks, seed, season, goals, catches, patience = job
    game = RealGame(0, "x")
    try:
        setup = {"seed": seed, "season": season, "goals": list(goals)}
        game.js(DRIVER.replace("SETUP;", json.dumps(setup) + ";"))
        order = {"clicks": clicks, "gap": PURCHASE_GAP, "catches": catches}
        look, purchases, error, stop = game.js("look()"), [], 0.0, time.time() + patience
        while len(look["times"]) < len(goals):
            if time.time() > stop:
                raise TimeoutError(f"only {look['baked']:.3g} baked")
            state = GameState(
                cookies=look["cookies"], total_baked=look["baked"], buildings=tuple(map(Building, look["amounts"])),
                upgrades_unlocked=frozenset(look["unlocked"]), upgrades_bought=frozenset(look["bought"]),
                season=season, santa_level=look["santa"], golden_clicks=look["golden"],
                achievements=look["achievements"])
            if look["cps"]:
                error = max(error, abs(Bakery(facts.game, state, time.time()).cps() / look["cps"] - 1))
            target = RULES[rule](state, clicks)
            owned = sum(look["amounts"]) + len(look["bought"])
            look = game.js(f"follow({json.dumps(order | {'kind': target.kind, 'name': target.name, 'price': target.price})})")
            if sum(look["amounts"]) + len(look["bought"]) > owned:
                purchases.append(target.name)
        return [look["times"][key] for key in sorted(look["times"], key=float)], purchases, error
    finally:
        game.close()


def play_simulated(job):
    facts, rule, clicks, seed, season, goals, catches, _ = job
    game = Simulation(facts, RULES[rule], clicks, seed, season, goals, catches=catches)
    game.play()
    return [game.times[goal] for goal in goals], [name for _, name, _ in game.purchases], 0.0


def without_luck(facts, options, goals):
    """No golden cookies, no season: both should make the same purchases at the same moments."""
    job = (facts, options.rule, options.clicks, 1, "", goals, False, options.patience)
    (real, bought, error), (simulated, planned, _) = play_real(job), play_simulated(job)
    same = next((n for n, pair in enumerate(zip(bought, planned)) if pair[0] != pair[1]), min(len(bought), len(planned)))
    print(f"Without luck: {same} of {len(bought)} purchases are the same, in the same order.")
    for goal, a, b in zip(goals, real, simulated):
        print(f"  {goal:8.3g} baked  real {a / 3600:7.4f} h  simulated {b / 3600:7.4f} h  {100 * (b / a - 1):+.2f}%")
    print(f"  largest difference in CpS: {error:.1e}")


def with_luck(facts, options, goals):
    """Golden cookies make every game different, so compare averages."""
    jobs = [(facts, options.rule, options.clicks, seed, options.season, goals, True, options.patience)
            for seed in range(1, max(options.games, 200) + 1)]
    with ProcessPoolExecutor(options.jobs) as pool:
        real = list(pool.map(play_real, jobs[: options.games]))
        simulated = list(pool.map(play_simulated, jobs, chunksize=5))
    print(f"With luck: {len(real)} real games, {len(simulated)} simulated ones. Average ± spread between games.")
    for column, goal in enumerate(goals):
        a, b = ([times[column] / 3600 for times, *_ in games] for games in (real, simulated))
        gap = statistics.mean(b) / statistics.mean(a) - 1
        error = math.hypot(*(statistics.stdev(x) / math.sqrt(len(x)) for x in (a, b))) / statistics.mean(a)
        print(f"  {goal:8.3g} baked  real {statistics.mean(a):6.3f} h ± {statistics.stdev(a):.3f}  "
              f"simulated {statistics.mean(b):6.3f} h ± {statistics.stdev(b):.3f}  {100 * gap:+.1f}% ± {100 * error:.1f}")
    print(f"  largest difference in CpS: {max(error for *_, error in real):.1e}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--games", type=int, default=0, help="real games with golden cookies; 0 leaves luck out")
    parser.add_argument("--rule", choices=tuple(RULES), default="now", help="which buying rule plays")
    parser.add_argument("--clicks", type=float, default=10, help="clicks per second")
    parser.add_argument("--goal", type=float, default=1e9, help="how many cookies to bake")
    parser.add_argument("--season", default="christmas", help='"christmas", or "" for ordinary days')
    parser.add_argument("--jobs", type=int, default=2, help="games at once; each one also runs a browser")
    parser.add_argument("--patience", type=float, default=600, help="seconds before a real game is given up")
    options = parser.parse_args()
    os.nice(10)
    goals = [goal for goal in GOALS if goal < options.goal] + [options.goal]
    (with_luck if options.games else without_luck)(Facts(), options, goals)


if __name__ == "__main__":
    main()
