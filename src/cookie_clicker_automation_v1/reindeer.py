"""Where a running reindeer will be a moment from now, by the formula the game moves it with."""

import math

FPS = 30  # steps of the game a second
STAY = 4.0  # seconds it takes to cross the window, however wide that is
START, MIDDLE = -128, 83.5  # where its picture starts, and from there to its middle


def ahead(x, y, width, seconds):
    """Its middle after this many seconds, given where its middle is now."""
    left = FPS * STAY * (1 - (x - MIDDLE - START) / width)  # steps it still has to go
    return x + width * seconds / STAY, y + hop(left) - hop(left - FPS * seconds)


def hop(steps_left):
    return abs(math.sin(steps_left * 0.1)) * 128
