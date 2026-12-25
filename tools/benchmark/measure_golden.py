"""Measure strategy.GOLDEN_TIMES: how much more than the plain income is really earned, thanks to golden cookies.

    uv run python tools/benchmark/measure_golden.py

The plain income is production and clicking without any effects, which is what the game shows.
"""

import argparse
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from simulation import Facts, Simulation

from cookie_clicker_automation_v1.strategy import GOLDEN_UPGRADES, choose

facts = None


class Meter(Simulation):
    """A game that compares what it earns with the plain income, for each set of golden cookie upgrades."""

    def __init__(self, *arguments):
        self.seconds, self.worth = Counter(), Counter()  # worth: earnings in seconds of plain income
        super().__init__(*arguments)

    def step(self):
        owned = " + ".join(name for name in GOLDEN_UPGRADES if self.owns(name)) or "no golden upgrades"
        plain, started, baked = self.bakery.income(self.clicks), self.time, self.baked
        super().step()
        if plain:
            self.seconds[owned] += self.time - started
            self.worth[owned] += (self.baked - baked) / plain


def play(job):
    global facts
    facts = facts or Facts()
    game = Meter(facts, choose, *job)
    game.play()
    return game.seconds, game.worth


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seeds", type=int, default=24, help="games for each speed and season")
    parser.add_argument("--jobs", type=int, default=4, help="processes at once")
    options = parser.parse_args()
    os.nice(10)
    with ProcessPoolExecutor(options.jobs) as pool:
        for season in ("christmas", ""):
            for clicks in (5, 10, 40):
                seconds, worth = Counter(), Counter()
                for a, b in pool.map(play, [(clicks, seed, season) for seed in range(options.seeds)]):
                    seconds.update(a)
                    worth.update(b)
                print(f"{season or 'ordinary days'}, {clicks} clicks/s:", flush=True)
                for times, owned in sorted((worth[owned] / seconds[owned], owned) for owned in seconds):
                    print(f"  {times:5.1f} times  with {owned}")


if __name__ == "__main__":
    main()
