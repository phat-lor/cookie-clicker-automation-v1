"""Timestamped messages for the terminal."""

import time


def log(message):
    try:
        print(time.strftime("%H:%M:%S"), message, flush=True)
    except (OSError, ValueError):
        pass  # the terminal is gone or the disk is full, which is no reason to stop playing
