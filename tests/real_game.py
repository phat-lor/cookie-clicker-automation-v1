"""Run the installed game's own code in a throwaway headless browser, away from the player's save."""

import itertools
import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from cookie_clicker_automation_v1 import install
from cookie_clicker_automation_v1.art import find_app
from cookie_clicker_automation_v1.inside import InsideGame

BROWSER = next(filter(None, map(shutil.which, ("chromium", "google-chrome", "chrome"))), None)
KEY = "k" * 40

# The Steam game runs on Chromium 87. Whatever is newer than that is taken away here,
# so that a script which uses it fails in the tests and not only on the player's computer.
AGE = """
for (const [owner, names] of [
    [Object, 'hasOwn groupBy'], [Map, 'groupBy'], [Promise, 'withResolvers try'], [Array, 'fromAsync'],
    [Array.prototype, 'at findLast findLastIndex toSorted toReversed toSpliced with'],
    [Object.getPrototypeOf(Int8Array.prototype), 'at findLast findLastIndex toSorted toReversed with'],
    [String.prototype, 'at isWellFormed toWellFormed'],
    [Set.prototype, 'union intersection difference symmetricDifference isSubsetOf isSupersetOf isDisjointFrom'],
    [Object.getPrototypeOf(Object.getPrototypeOf([].values())), 'map filter take drop flatMap reduce toArray forEach some every find'],
    [Crypto.prototype, 'randomUUID'], [AbortSignal, 'any timeout'], [Element.prototype, 'checkVisibility'],
    [window, 'structuredClone reportError scheduler Iterator']
]) for (const name of names.split(' ')) delete owner[name];
1"""


class RealGame:
    def __init__(self, port, key, source=None):
        """`source` replaces the mod, for instance to try the host with made-up parts."""
        self.folder = Path(tempfile.mkdtemp(prefix="cookie-test-"))
        self.mod = self.folder / "main.js"
        self.mod.write_text(source or install.joined_source(port, key), encoding="utf-8")
        page = (find_app() / "src/index.html").as_uri()
        self.process = subprocess.Popen(
            [*self._leash(), BROWSER, "--headless=new", "--remote-debugging-port=0", "--no-first-run", "--mute-audio",
             f"--user-data-dir={self.folder / 'profile'}", "--window-size=1280,900", "--allow-file-access-from-files",
             "--enable-features=IntensiveWakeUpThrottling:grace_period_seconds/1",
             "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", page],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.socket = None
        self.numbers = itertools.count(1)
        try:
            debug = self._wait(lambda: (self.folder / "profile/DevToolsActivePort").read_text().split()[0])
            tabs = f"http://127.0.0.1:{debug}/json"
            target = self._wait(lambda: next(t for t in json.load(urllib.request.urlopen(tabs))
                                             if t["type"] == "page" and "index.html" in t["url"]))
            self.socket = connect(target["webSocketDebuggerUrl"], max_size=None, legacy=True)
            self._wait_until_ready()
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _leash():
        """On Linux, take the browser down with the tests when they are killed before they can close it."""
        by_hand = shutil.which("setpriv") and threading.current_thread() is threading.main_thread()
        return ["setpriv", "--pdeathsig", "KILL"] if by_hand else []

    def _wait_until_ready(self):
        self._wait(lambda: 1 / self.js("typeof Game !== 'undefined' && Game.ready ? 1 : 0"), 30)
        self.js(AGE)

    @staticmethod
    def _wait(attempt, seconds=15):
        end = time.time() + seconds
        while True:
            try:
                return attempt()
            except Exception:
                if time.time() > end:
                    raise
                time.sleep(0.1)

    def call(self, method, **params):
        number = next(self.numbers)
        self.socket.send(json.dumps({"id": number, "method": method, "params": params}))
        while True:
            answer = json.loads(self.socket.recv(timeout=20))
            if answer.get("id") == number:
                return answer.get("result", answer)

    def js(self, code):
        answer = self.call("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in answer:
            raise RuntimeError(answer["exceptionDetails"])
        return answer["result"].get("value")

    def minimize(self, yes=True):
        """Minimize the browser's own window, so the page is hidden and its timers are slowed for real."""
        window = self.call("Browser.getWindowForTarget")["windowId"]
        state = "minimized" if yes else "normal"
        self.call("Browser.setWindowBounds", windowId=window, bounds={"windowState": state})
        self._wait(lambda: 1 / (self.js("document.hidden") is yes))

    def reload(self):
        self.js("window.old = true")
        self.call("Page.reload")
        self._wait(lambda: 1 / (not self.js("window.old")))
        self._wait_until_ready()

    def load_mod(self):
        self.check_script(self.mod.read_text(encoding="utf-8"))
        self.js(f"Game.LoadMod({json.dumps(self.mod.as_uri())})")

    def check_script(self, script):
        """One part that is broken, or only half-written, takes all the others down with it. Say so, instead of waiting."""
        self.call("Runtime.enable")
        found = self.call("Runtime.compileScript", expression=script, sourceURL="", persistScript=False)
        self.call("Runtime.disable")
        if "exceptionDetails" in found:
            problem = found["exceptionDetails"]
            raise RuntimeError(f"The mod can't be read, line {problem['lineNumber'] + 1}: {problem['exception']['description']}. "
                               "Check each file in mod/ with node --check. Somebody may be writing one right now.")

    def close(self):
        """Close the browser, and wait until it has let go of its folder."""
        try:
            self.socket.send(json.dumps({"id": 0, "method": "Browser.close"}))
            self.process.wait(10)
        except (AttributeError, ConnectionClosed, OSError, subprocess.TimeoutExpired):
            self.process.kill()
            self.process.wait(10)
        if self.socket:
            self.socket.close()
        end = time.time() + 5
        while self.folder.exists() and time.time() < end:
            shutil.rmtree(self.folder, ignore_errors=True)
            time.sleep(0.05)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def until(check, seconds=8):
    end = time.time() + seconds
    while not check():
        assert time.time() < end, "took too long"
        time.sleep(0.02)


@contextmanager
def linked_game(parts=None):
    """The real game with the mod in it, and the bot's side of the connection.

    `parts` is JavaScript that takes the place of the suite's own parts. Gives (link, game, news from the game).
    """
    news, port = [], free_port()
    link = InsideGame(news.append, port, KEY)
    assert link.start()
    source = None
    if parts is not None:
        host = install.read("main.js").replace("__PORT__", str(port)).replace("__KEY__", KEY)
        source = f"(function () {{\n{parts}\n{host}\n}})();"
    game = None
    try:
        game = RealGame(port, KEY, source)
        game.load_mod()
        until(lambda: link.connected)
        yield link, game, news
    finally:
        if game:
            game.close()
        link.stop()


@contextmanager
def stopped_loop(game):
    """Stop the game's own loop, as if its timers never fired."""
    game.js("window.realLoop = Game.Loop; Game.Loop = () => {}; 1")
    time.sleep(0.2)
    game.js("Game.time = Date.now(); Game.accumulatedDelay = 0; 1")
    try:
        yield
    finally:
        game.js("Game.Loop = window.realLoop; Game.time = Date.now(); Game.accumulatedDelay = 0; Game.Loop(); 1")


@contextmanager
def heartbeat(link, rate):
    """What the bot's own clicking thread does: it names the pace once, then sends 15 heartbeats a second."""
    stop = threading.Event()

    def beat():
        link.order(do="pace", rate=rate)
        while not stop.wait(1 / 15):
            link.order(do="tick")

    thread = threading.Thread(target=beat)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
        link.order(do="pace", rate=0)


def heard(news, kind):
    return [m for m in news if m.get("type") == kind]


def answers(link, news, kind, send):
    """What the game says to one order. The look that follows shows that the order has been dealt with."""
    news.clear()
    send()
    link.look()
    until(lambda: heard(news, "state"))
    return heard(news, kind)
