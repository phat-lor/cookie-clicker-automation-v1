"""Run the installed game the way Steam starts it, far away from the player's game, save and Steam account.

On Steam an app (start.js) sits around the game's page and answers its messages. `Desktop` answers them the same way,
but keeps the save files, the cloud and the Steam achievements in memory. The page itself, its Steam script and its mod
loader are the installed ones. See the differences at `SteamGame`.
"""

import base64
import contextlib
import json
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import real_game
from real_game import RealGame
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from cookie_clicker_automation_v1 import install

STEAM_NAMES = {"zero", *map(str, range(1, 2000))}  # Steam knows each achievement by its number in the game
STEAM_TIME = 0.005  # what the app answers by itself overtakes what it has to ask Steam

# The page's end of the bridge, like preload.js. Electron freezes it and copies whatever crosses it.
PRELOAD = """(() => {
	const post = window.__toApp, listeners = [], copy = window.structuredClone || (data => data);
	delete window.__toApp;
	const api = {
		send: (channel, data) => { if (channel == 'toMain') post(JSON.stringify([Date.now(), copy(data)])); },
		receive: (channel, func) => { if (channel == 'fromMain') listeners.push(func); }
	};
	Object.values(api).forEach(Object.freeze);
	Object.defineProperty(window, 'api', { value: Object.freeze(api), enumerable: true });
	const waiting = {};
	let gone = false, front = true;
	Document.prototype.hasFocus = () => front;
	Object.defineProperty(window, '__bench', { value: Object.freeze({
		hear: message => listeners.slice().forEach(func => func(message)),
		settle: () => new Promise(done => { const id = Math.random(); waiting[id] = done; post(JSON.stringify([id])); }),
		settled: id => waiting[id](),
		focus: yes => { front = yes; dispatchEvent(new Event(yes ? 'focus' : 'blur')); },
		vanish: () => { gone = true; }
	}) });
	// The first listeners on the page, so that none of the others hear about it when the app drops its window.
	for (const kind of ['beforeunload', 'visibilitychange', 'pagehide', 'freeze', 'unload']) {
		addEventListener(kind, event => { if (gone) event.stopImmediatePropagation(); }, true);
	}
})();
"""


def text(value):
    return value if isinstance(value, str) else json.dumps(value)


def encode(sections):
    """Turn a save's list of sections back into the text the game writes. The other way is state.decode."""
    body = base64.b64encode("|".join(sections).encode()).decode()
    return quote(body + "!END!", safe="@*_+-./")


def write_mod(folder, code, **info):
    """Make a mod folder that the game's loader accepts."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "info.txt").write_text(json.dumps({"Name": folder.name, "ID": folder.name, **info}), encoding="utf-8")
    (folder / "main.js").write_text(code, encoding="utf-8")
    return folder


class Desktop:
    """What start.js does around the page. The methods come in its order and are named after the messages.

    `disk`, `cloud` and `achievements` are what the real app would have on the drive and on Steam. Anything else that
    would leave the game, such as opening a website, is only written down in `outside`.
    """

    def __init__(self, mods, disk=None, cloud=None, steam=True):
        self.mods = Path(mods)  # holds local and workshop
        self.disk, self.cloud, self.achievements = dict(disk or {}), dict(cloud or {}), []
        self.steam = steam  # whether Steam is there when the app starts
        self.cloud_on = True  # the player's own switch in Steam
        self.cloud_works = True
        self.slow = {}  # seconds that Steam takes for a message, by its name
        self.clock = time.monotonic
        self.chosen_folder = None  # what the player picks when asked for a folder
        self.messages, self.answers, self.outside = [], [], []
        self.deliver = self.open_page = self.close_window = lambda *_: None
        self.start()

    def start(self):
        """Begin a new run of the app. Only what is on the drive and on Steam is left from the last one."""
        self.over, self.times_loaded, self.looks, self.due = False, 0, 0, []
        self.connected = None  # not tried yet
        self.granted, self.granting = [], False

    def send(self, name, data=None, callback=0):
        if self.over:
            return
        message = {"id": name, "callback": callback or 0} | ({} if data is None else {"data": data})
        self.answers.append(message)
        self.deliver(message)

    def later(self, seconds, action):
        self.due.append((self.clock() + seconds, action))

    def run_due(self):
        """Timers, and answers that Steam gives in its own time."""
        due = self.due
        while due is self.due and (ready := [item for item in due if item[0] <= self.clock()]):
            first = min(ready, key=lambda item: item[0])
            due.remove(first)
            first[1]()

    def from_steam(self, name, action):
        self.later(self.slow.get(name, STEAM_TIME), action)

    def hear(self, message, sent_at=None):
        """One message from the page. An unknown one gets no answer, and neither does one without its contents."""
        message = {"id": message} if isinstance(message, str) else message
        if message is None:  # start.js trips over nothing at all, and Electron stops everything with an error box
            self.over = True
            return self.outside.append(("error box", "Cannot read property 'id' of undefined"))
        self.messages.append({"time": time.time() if sent_at is None else sent_at / 1000, **message})
        self.handle(message)

    def handle(self, message):
        if self.over:
            return
        name = message.get("id") or ""
        act = getattr(self, "on_" + name.replace(" ", "_"), None)
        if not act:
            return
        try:
            act(message, message.get("callback") or 0)
        except Exception as problem:
            self.send("electron error", f"[{name}] - {problem!r}")

    # The app itself

    def on_ping(self, message, callback):
        self.send("ping", message, callback)

    def on_init_bridge(self, _, callback):
        """Without Steam this is the tidy case that start.js was written for. The real library throws an error instead."""
        self.times_loaded += 1
        self.looks = 0
        if self.connected is None:
            self.connected = self.steam
        news = {"DEV": 0, "BETA": 0, "timesLoaded": self.times_loaded}
        self.send("greenworks loaded" if self.connected else "couldn't load greenworks, might be offline", news, callback)

    def on_wipe_save(self, *_):
        self.granted = []

    def on_quit(self, *_):
        self.over = True
        self.close_window()

    def on_reload(self, message, _):
        self.open_page("?modless=1" if message.get("modless") else "")

    def on_get_playersN(self, _, callback):
        if not self.connected:
            return self.send("data", {"playersN": 1}, callback)
        self.from_steam("get playersN", lambda: self.send("data", {"playersN": 4321}, callback))

    # Achievements

    def on_get_achiev(self, message, _):
        name = text(message.get("achiev") or "")
        if self.connected and name and name not in self.granted:
            self.from_steam("get achiev", lambda: self.grant(name))

    def grant(self, name):
        if name not in STEAM_NAMES:
            return
        self.granted.append(name)
        if name not in self.achievements:
            self.achievements.append(name)

    def on_get_achievs(self, message, _):
        if not self.connected:
            return
        names = [text(name) for name in message["list"]]
        names = [name for name in dict.fromkeys(names) if name in STEAM_NAMES and name not in self.granted]
        if names and not self.granting:
            self.granting = True
            self.grant_next(names)

    def grant_next(self, names):
        """One a second."""
        self.on_get_achiev({"achiev": names.pop(0)}, 0)
        if names:
            self.later(1, lambda: self.grant_next(names))
        else:
            self.granting = False

    def on_reset_achievs(self, *_):
        if self.connected:
            self.achievements, self.granted = [], []

    # Saves

    def on_save(self, message, callback):
        if message.get("data"):
            self.disk["save.cki"] = text(message["data"])
            self.send("saved", 0, callback)

    def on_backup(self, *_):
        if "save.cki" in self.disk:
            self.disk["OLDsave.cki"] = self.disk["save.cki"]

    def on_load(self, message, callback):
        self.looks += 1
        name = "OLDsave.cki" if message.get("backup") else "save.cki"
        self.send("load", self.disk.get(name) or 0, callback)

    def on_cloud_check(self, *_):
        if not (self.connected and self.cloud_on):
            return self.send("cloud off")
        self.send("cloud on")
        used = sum(map(len, self.cloud.values()))
        self.from_steam("cloud check", lambda: self.send("cloud quota", ["104857600", str(104857600 - used)]))

    def on_cloud_save(self, message, callback):
        if not message.get("data"):
            return
        if not (self.connected and self.cloud_on):
            return self.send("cloud save failed", 0, callback)
        self.from_steam("cloud save", lambda: self.cloud_saved(text(message["data"]), callback))
        self.on_cloud_check()

    def cloud_saved(self, data, callback):
        if not self.cloud_works:
            return self.send("cloud save failed", 0, callback)
        self.cloud["save.txt"] = data
        self.send("cloud on")
        self.send("cloud saved", 0, callback)

    def on_cloud_read(self, _, callback):
        if not (self.connected and self.cloud_on):
            return self.send("cloud read", 0, callback)
        self.from_steam("cloud read", lambda: self.cloud_found(callback))

    def cloud_found(self, callback):
        if self.cloud_works and "save.txt" in self.cloud:
            self.send("cloud on")
            return self.send("cloud read", self.cloud["save.txt"] or 0, callback)
        self.send("cloud read", 0, callback)

    def on_cloud_purge(self, *_):
        if self.connected and self.cloud_works and "save.txt" in self.cloud:
            self.from_steam("cloud purge", self.cloud_purged)

    def cloud_purged(self):
        self.cloud.pop("save.txt", None)
        self.on_cloud_check()
        self.send("cloud purge ok")

    # Things outside the game

    def on_url(self, message, _):
        address = (message.get("url") or "").replace("file://", "https://", 1)
        if address.startswith(("http://", "https://")):
            self.outside.append(("open website", address))

    def on_open_workshop(self, message, _):
        if self.connected and message.get("loc"):
            self.outside.append(("open overlay", message["loc"]))
        elif not message.get("loc"):
            self.outside.append(("open website", "steam://url/SteamWorkshopPage/1454400"))

    def in_app(self, place):
        return str(self.mods.parent / place.replace("DIR", "", 1).strip("/")) if place.startswith("DIR") else place

    def on_open_folder(self, message, _):
        if message.get("loc"):
            self.outside.append(("open folder", self.in_app(message["loc"])))

    def on_select_folder(self, message, callback):
        if message.get("loc"):
            self.outside.append(("ask for folder", self.in_app(message["loc"])))
            self.send("selected folder", self.chosen_folder and [str(self.chosen_folder)], callback)

    # Mods

    def on_select_mod(self, message, callback):
        if not message.get("loc"):
            return
        place = message["loc"]
        if not Path(place, "info.txt").exists():
            return self.send("selected mod", {"error": "No info.txt file found."}, callback)
        info = read_info(Path(place, "info.txt"))
        if not info:
            return self.send("selected mod", {"error": "Invalid info.txt file."}, callback)
        mod = {"path": place, "info": info, "name": info["Name"], "desc": info.get("Description") or "", "id": info["ID"],
               "disabled": bool(info.get("Disabled")), "dependencies": info.get("Dependencies") or []}
        image = Path(place, "thumbnail.png")
        if image.exists():
            mod["imgSize"] = image.stat().st_size / 2**20
            if mod["imgSize"] < 1:
                mod["img"] = f"{place}/thumbnail.png"
        self.send("selected mod", mod, callback)

    def on_publish_mod(self, message, callback):
        """Never publishes anything."""
        if not self.connected or not message.get("mod"):
            problem = "No mod selected." if self.connected else "No Steam connection."
            return self.send("published mod", {"error": problem}, callback)
        self.outside.append(("publish mod", message["mod"]["path"]))
        done = {"success": True} if message.get("update") else {"success": True, "out": "1"}
        self.from_steam("publish mod", lambda: self.send("published mod", done, callback))

    def on_get_published_mods(self, _, callback):
        if self.connected:
            self.from_steam("get published mods", lambda: self.send("published mods list", {"list": []}, callback))

    def on_load_mods(self, _, callback):
        found, known = [], []
        for kind in ("local", "workshop"):
            folder = self.mods / kind
            folder.mkdir(parents=True, exist_ok=True)
            for item in sorted(folder.iterdir(), key=lambda item: item.name.lower()):
                if (item.is_dir() or item.is_symlink()) and item.name != "_zipped" and (item / "info.txt").exists():
                    found.append((folder, item.name))
        mods = []
        for folder, name in found:
            place = f"{folder}/{name}"
            mod = {"local": folder.name == "local", "dir": place, "path": name, "infoFile": f"{place}/info.txt",
                   "jsFile": f"{place}/main.js" if Path(place, "main.js").exists() else 0,
                   "info": read_info(Path(place, "info.txt"))}
            if mod["info"]:
                info = mod["info"]
                if info["ID"] in known:
                    continue
                known.append(info["ID"])
                mod |= {"id": info["ID"], "disabled": bool(info.get("Disabled")),
                        "dependencies": info.get("Dependencies") or [], "workshop": info.get("Workshop") or False}
            mods.append(mod)
        self.send("mods loaded", mods, callback)

    def on_sync_mods(self, _, callback):
        """Nothing is subscribed to, so there is never anything new."""
        if not self.connected:
            return self.send("mods synced", "failed to sync mods.", callback)
        self.from_steam("sync mods", lambda: self.send("mods synced", [], callback))

    def on_unsubscribe_workshop(self, message, callback):
        if self.connected and message.get("loc"):
            self.outside.append(("unsubscribe", message["loc"]))
            self.from_steam("unsubscribe workshop", lambda: self.send("unsubscribed workshop", True, callback))

    # The window and the player's status

    def on_fullscreen(self, message, _):
        self.outside.append(("fullscreen", bool(message.get("on"))))

    def on_log_to_file(self, message, _):
        for name, contents in message.get("list") or []:
            self.disk[f"file_outputs/{re.sub('[^0-9A-Za-z ]+', '', text(name))}.txt"] = text(contents)

    def on_update_presence(self, message, _):
        if self.connected and message.get("arr"):
            self.outside.append(("status", message["arr"][0]))


def read_info(path):
    """A mod's description, or 0 if the game would call the mod broken. An unreadable file is an error, as in the app."""
    try:
        info = json.loads(path.read_bytes().decode("utf-8", "replace"))
    except ValueError:
        return 0
    if not isinstance(info, dict) or not (info.get("Name") and info.get("ID")):
        return 0
    info["ID"] = re.sub(r"\W+", " ", info["ID"], flags=re.ASCII)
    return info


class SteamGame(RealGame):
    """The installed game as Steam starts it, with everything RealGame can do.

    `mods` are folders with info.txt and main.js. Leave it out for our own mod, put there by our own installer.
    `storage` is what the browser's own storage holds at first. Without it the player has only chosen a language,
    and with an empty one the game starts by asking for that. `errors` collects what the page's scripts didn't catch.
    Differences from the real app: a newer browser without a window of its own (what came after Chromium 87 is taken
    away, see AGE), no loading picture first, a Steam that answers within milliseconds unless `desktop.slow` says
    otherwise, and no Steam overlay or workshop.
    """

    desktop = None

    def __init__(self, port=0, key="x", mods=None, disk=None, cloud=None, steam=True, storage=None):
        self.page = (real_game.find_app() / "src/index.html").as_uri()
        self.app = Path(tempfile.mkdtemp(prefix="cookie-steam-"))  # stands in for the app's own folder
        (self.app / "src").mkdir()
        (self.app / "src/index.html").write_text("The game never runs here without its app.")
        self.add_mods(port, key, mods)
        with patch.object(real_game, "find_app", lambda: self.app):
            super().__init__(port, key)
        self.errors, self.console = [], []
        self.pages = 0  # goes up each time the game's page is opened
        self.front = True
        self.closed = threading.Event()
        self.desktop = Desktop(self.app / "mods", disk, cloud, steam)
        self.desktop.deliver = lambda message: self._tell(
            "Runtime.evaluate", expression=f"window.__bench && __bench.hear({json.dumps(message)})")
        self.desktop.open_page = self._open
        self.desktop.close_window = self._drop_page
        try:
            self._connect()
            self._begin({"CookieClickerLang": "EN"} if storage is None else storage)
        except BaseException:
            self.close()
            raise

    def add_mods(self, port, key, mods):
        if mods is None:
            with patch.object(install, "private_key", lambda: key):
                install.install(self.app, port)
        for folder in mods or []:
            shutil.copytree(folder, self.app / "mods/local" / Path(folder).name)

    # The app's end of the bridge

    def _connect(self):
        address = f"ws://127.0.0.1:{self.socket.remote_address[1]}{self.socket.request.path}"
        self.line = connect(address, max_size=None).__enter__()
        self._tell("Runtime.enable")
        self._tell("Page.enable")
        self._tell("Runtime.addBinding", name="__toApp")
        self._tell("Page.addScriptToEvaluateOnNewDocument", source=PRELOAD + getattr(real_game, "AGE", ""))
        self.call("Page.enable")
        threading.Thread(target=self._listen, daemon=True).start()

    def _tell(self, method, **params):
        """Send a command without waiting for its result."""
        with contextlib.suppress(ConnectionClosed):
            self.line.send(json.dumps({"id": next(self.numbers), "method": method, "params": params}))

    def _listen(self):
        """Deal with one message at a time, in the order they were sent, like the app."""
        while True:
            try:
                event = json.loads(self.line.recv(timeout=0.002 if self.desktop.due else 0.05))
            except TimeoutError:
                event = {}
            except (ConnectionClosed, OSError):
                return
            try:
                self._hear(event.get("method"), event.get("params"))
                self.desktop.run_due()
            except Exception as problem:
                self.errors.append(f"The bench itself failed: {problem!r}")

    def _hear(self, method, news):
        if method == "Runtime.bindingCalled":
            stamp, *message = json.loads(news["payload"])
            if message:
                self.desktop.hear(message[0], stamp)
            else:  # from `settle`: the answers that Steam is about to give go first
                self.desktop.later(2 * STEAM_TIME, lambda: self._tell(
                    "Runtime.evaluate", expression=f"__bench.settled({stamp!r})"))
        elif method == "Page.frameNavigated":
            # The app may play sounds before the first click, unlike a browser.
            self._tell("Runtime.evaluate", expression=f"__bench.focus({json.dumps(self.front)})", userGesture=True)
            if news["frame"]["url"] == "about:blank":
                self._tell("Emulation.setScriptExecutionDisabled", value=False)
                self.closed.set()
            elif news["frame"]["url"].startswith(self.page):
                self.pages += 1
        elif method == "Runtime.exceptionThrown":
            problem = news["exceptionDetails"]
            words = problem.get("exception", {}).get("description") or problem["text"]
            if "The play() request was interrupted" not in words:  # the game's own music changes tracks like that
                self.errors.append(words)
        elif method == "Runtime.consoleAPICalled":
            self.console.append(" ".join(str(part.get("value", part.get("description"))) for part in news["args"]))
        elif method == "Page.javascriptDialogOpening":  # Electron never asks. The page just stays where it is.
            self._tell("Page.handleJavaScriptDialog", accept=news["type"] != "beforeunload")

    def _open(self, query=""):
        self._tell("Page.navigate", url=self.page + query)

    def _begin(self, storage=None):
        """Start the app, with this in the browser's storage if something is given. Only the first page is to find it."""
        fill = "" if storage is None else f"localStorage.clear(); Object.assign(localStorage, {json.dumps(storage)});"
        script = self.call("Page.addScriptToEvaluateOnNewDocument", source=f"if (location.protocol === 'file:') {{ {fill} }}")
        before = self.pages
        self.closed.clear()
        self._open()
        self._wait(lambda: 1 / (self.pages > before))  # not by asking the page, which can't answer while it changes
        self.call("Page.removeScriptToEvaluateOnNewDocument", identifier=script["identifier"])
        if self.js("!!localStorage.getItem('CookieClickerLang')"):
            self._wait_until_ready()

    def _drop_page(self):
        """The real app destroys its window, so the page stops at once and none of its closing handlers run."""
        self._tell("Runtime.evaluate", expression="__bench.vanish()")
        self._tell("Emulation.setScriptExecutionDisabled", value=True)
        self._tell("Page.navigate", url="about:blank")

    def _wait_until_ready(self):
        """Until the game has asked for its save and has been given one."""
        if not self.desktop:
            return
        # It looks at the save twice: for the order of the mods, and then to load it.
        self._wait(lambda: self.js("Game.ready") and self.desktop.looks >= 2 or 1 / 0, 30)
        self.settle()

    # For tests

    @property
    def disk(self):
        return self.desktop.disk

    @property
    def cloud(self):
        return self.desktop.cloud

    @property
    def achievements(self):
        return self.desktop.achievements

    def sent(self, *names):
        """The messages with these names since `forget`, or all of them. Each has its time and its contents."""
        return [message for message in list(self.desktop.messages) if not names or message["id"] in names]

    def forget(self):
        self.settle()
        self.desktop.messages.clear()

    def settle(self):
        """Wait until the app has answered everything the game has sent so far."""
        self.js("__bench.settle()")

    @contextlib.contextmanager
    def reloading(self):
        """Do something that makes the game reload, then wait for the new page."""
        before = self.pages
        yield
        self._wait(lambda: 1 / (self.pages > before))
        self._wait_until_ready()

    def reload(self, modless=False):
        with self.reloading():
            self.js(f"Steam.reload({'{modless: 1}' if modless else ''}); 1")

    def load_mod(self):
        """The game has already loaded it by itself."""

    def focus(self, yes=True):
        """Put the window in front of the others, or behind them."""
        self.front = yes
        self.js(f"__bench.focus({json.dumps(yes)})")
        self.desktop.send("window focus" if yes else "window blur")

    def minimize(self, yes=True):
        self.focus(not yes)
        super().minimize(yes)

    def close_window(self):
        """The player closes the window. The game gets no chance to save."""
        self.desktop.over = True
        self._drop_page()
        self.wait_for_quit()

    def wait_for_quit(self):
        """Wait until the app has quit. The page is gone then."""
        assert self.closed.wait(10), "the game is still open"

    def restart(self, storage=None):
        """Start the app again. If it is still open, it is killed first.

        Give an earlier copy of `storage` for a crash: what the page stored in the browser in the last five seconds or
        so is lost then, but not what the app wrote to the save file.
        """
        if self.desktop.over:
            self.wait_for_quit()
        else:
            self.close_window()
        self.desktop.start()
        self._begin(storage)

    def close(self):
        if hasattr(self, "line"):
            self.line.close()
        super().close()
        shutil.rmtree(self.app, ignore_errors=True)
