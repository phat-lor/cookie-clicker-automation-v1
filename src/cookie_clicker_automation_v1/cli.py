"""Command line options."""

import argparse
import signal
import sys
import threading
from pathlib import Path

from .art import find_app, find_art
from .bot import Bot
from .hud import start_hud
from .install import install, uninstall
from .link import Link, send
from .log import log
from .screen import can_see
from .settings import Settings


def check(options):
    """Show what the screen way of playing sees, without clicking anything. Linux only."""
    import cv2

    from .vision import Vision
    from .window import GameWindow

    window = GameWindow()
    image = window.capture()
    if image is None:
        raise SystemExit("Cookie Clicker isn't on screen. Start it from Steam first.")
    vision = Vision(options.art or find_art())
    big = vision.big_cookie(image)
    targets = ([big[0]] if big else []) + vision.shimmers(image)
    santa = vision.santa_button(image)
    targets += [santa] if santa else []
    for t in targets:
        log(f"See {t.kind} at {t.x}, {t.y} (match {t.score:.2f})")
        cv2.circle(image, (t.x, t.y), 40, (0, 255, 0), 3)
        cv2.putText(image, t.kind, (t.x - 40, t.y - 48), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    if not targets:
        log("Nothing recognised")
    cv2.imwrite(options.check, image)
    log(f"Saved {options.check}")


def img_folder(text):
    """The game's img folder, checked before anything relies on it."""
    folder = Path(text).expanduser().resolve()
    if not (folder / "goldCookie.png").exists():
        raise argparse.ArgumentTypeError(f"{folder} isn't Cookie Clicker's img folder")
    return folder


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # old Windows consoles can't show every character
    parser = argparse.ArgumentParser(
        prog="cookie-clicker-automation-v1",
        description="Plays the dull parts of Cookie Clicker for you, with a HUD to steer it.",
    )
    parser.add_argument("command", nargs="?", default="run",
                        choices=("run", "install", "uninstall", "toggle", "pause", "start", "panic", "quit"),
                        help="run it (default), set up or remove the in-game part, or control the one running; "
                             "panic switches blatant mode off")
    parser.add_argument("--no-hud", action="store_true", help="run in the terminal only")
    parser.add_argument("--rate", type=float, help="big cookie clicks per second for this run, 1 to 45")
    parser.add_argument("--paused", action="store_true", help="start paused")
    parser.add_argument("--seconds", type=float, default=0, help="stop after this long (default: run until you quit)")
    parser.add_argument("--check", metavar="FILE.png", help="save a picture of what it sees, and click nothing")
    parser.add_argument("--art", type=img_folder, help="the game's img folder, if it isn't found by itself")
    options = parser.parse_args()

    if options.command in ("install", "uninstall"):
        set_up(options)
        return
    if options.command != "run":
        order = {"set": {"blatant": False}} if options.command == "panic" else {"do": options.command}
        if not send(order):
            raise SystemExit("It isn't running. Start it with: uv run cookie-clicker-automation-v1")
        return
    if options.check:
        if not can_see():
            raise SystemExit("--check looks at the screen, which only works on Linux with X11 or XWayland.")
        check(options)
        return
    if send({"set": {"hud_x": -1, "hud_y": -1, "hud_hide": False}}):  # perhaps the panel got lost
        raise SystemExit("It's already running. Its panel is back in its usual place.")

    settings = Settings()
    if options.rate is not None:
        settings.override("rate", options.rate)
    if options.paused:
        settings.override("start_paused", True)
    run(settings, options)


def set_up(options):
    app = options.art.parents[1] if options.art else find_app()
    try:
        if options.command == "install":
            print(f"Added the in-game part to {install(app)}")
            print("Restart Cookie Clicker once. After that the bot can play while the game is minimized.")
        elif uninstall(app):
            print("Removed the in-game part. Restart Cookie Clicker to finish.")
        else:
            print("The in-game part wasn't installed.")
    except OSError as problem:
        raise SystemExit(str(problem)) from None


def run(settings, options):
    bot = Bot(settings, options.art)
    link = Link(bot.status, bot.handle, extra=bot.catalogue)
    link.start()
    hud = None if options.no_hud else start_hud(bot.art)
    if hud is None and not options.no_hud:
        log("No panel: it needs Quickshell or PySide6. It plays without one too. To add it: uv sync --extra window-hud")
    signal.signal(signal.SIGTERM, lambda *_: bot.stop.set())
    if options.seconds:
        timer = threading.Timer(options.seconds, bot.stop.set)
        timer.daemon = True
        timer.start()
    log("Running. Leave this window open. To stop, press Quit in the panel, or Ctrl+C here.")
    try:
        bot.run()
    except KeyboardInterrupt:
        pass
    finally:
        link.stop()
        if hud:
            hud.terminate()
