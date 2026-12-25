"""A pretend game that speaks the mod's language, for races and odd messages. No browser needed."""

import base64
import hashlib
import hmac
import json
import threading
import time
from pathlib import Path
from urllib.parse import quote

from websockets.sync.client import connect

KEY = "k" * 40
N_UPGRADES = 860


def save_text(cookies=5000.0, total=1e6, cps=100.0, owned=None, unlocked=(), bought=(), lumps=0, santa=0, season="",
              prestige=0, saved_at=None, buffs="", vault="", achievements=0, levels=None, clicks=1, raw_misc=None):
    misc = ["0"] * 54
    misc[0], misc[1], misc[2] = repr(float(cookies)), repr(float(total)), str(clicks)
    misc[18], misc[22], misc[25], misc[42], misc[47], misc[51] = str(santa), season, str(prestige), str(lumps), vault, str(cps)
    for i, v in (raw_misc or {}).items():
        misc[i] = v
    owned = list(owned or [10, 5]) + [0] * 20
    levels = list(levels or []) + [0] * 20
    buildings = "".join(f"{n},{n},0,{levels[i]},,0,{n};" for i, n in enumerate(owned[:20]))
    flags = "".join(("1" if i in unlocked or i in bought else "0") + ("1" if i in bought else "0") for i in range(N_UPGRADES))
    wins = "1" * achievements + "0" * (600 - achievements)
    when = int((time.time() if saved_at is None else saved_at) * 1000)
    sections = ["2.053", "", f"1;2;{when};Bakery;abcde;0", "111", ";".join(misc) + ";", buildings, flags, wins, buffs, ""]
    return quote(base64.b64encode("|".join(sections).encode()).decode() + "!END!")


class FakeGame:
    """Answers like mod/main.js does. `bank` and `price` make a tiny shop that sells anything."""

    def __init__(self, port, key=KEY, bank=1e6, save=None, delay=0.0, hello=True, catalogue=None, extra_state=None):
        self.bank, self.delay, self.orders, self.bought = bank, delay, [], []
        self.save = save or (lambda: save_text(cookies=self.bank))
        self.extra_state = extra_state or {}
        self.ascending = self.asleep = self.silent = False
        self.answer_buys = True
        self.pace, self.made, self.since = 0, 0.0, time.monotonic()
        self.lock = threading.Lock()
        self.ws = connect(f"ws://127.0.0.1:{port}", origin="file://", max_size=None, compression=None)
        if hello:
            self.say(type="hello", nonce="n", version=2.053)
            order = json.loads(self.ws.recv(timeout=5))
            assert order["proof"] == hmac.new(key.encode(), b"bot n", hashlib.sha256).hexdigest()
            self.say(type="proof", proof=hmac.new(key.encode(), f"game {order['nonce']}".encode(), hashlib.sha256).hexdigest())
            self.say(**({"type": "catalogue", "items": [], "presets": []} | (catalogue or {})))
        self.thread = threading.Thread(target=self.live, daemon=True)
        self.thread.start()

    def say(self, **message):
        with self.lock:
            self.ws.send(json.dumps(message))

    def clicks_due(self):
        now = time.monotonic()
        if not (self.asleep or self.ascending or self.silent):
            self.made += self.pace * min(2, now - self.since)
        self.since = now

    def state(self, full):
        self.clicks_due()
        news = {"type": "state", "bank": self.bank, "baked": 1e6, "cps": 100.0, "clicks": 1, "golden": 0, "hidden": False,
                "ascending": self.ascending, "asleep": self.asleep, "veil": False, "blatant": False, "made": int(self.made),
                "cookie": [170, 400, 128]} | self.extra_state
        if full:
            news["save"] = self.save()
        self.say(**news)

    def live(self):
        try:
            for line in self.ws:
                order = json.loads(line)
                self.orders.append((time.monotonic(), order))
                if self.silent:
                    continue
                if self.delay:
                    time.sleep(self.delay)
                if order["do"] == "pace":
                    self.clicks_due()
                    self.pace = order["rate"]
                elif order["do"] == "state":
                    self.state(order.get("save"))
                elif order["do"] == "buy" and self.answer_buys and not self.asleep and not self.ascending:
                    self.buy(order)
                elif order["do"] == "insight":
                    self.say(type="insight", cards=[])
        except Exception:
            pass

    def buy(self, order):
        price = order["most"] / 1.001 - 1
        ok = price <= self.bank
        if ok:
            self.bank -= price
            self.bought.append(order["name"])
        self.say(type="bought", name=order["name"], ok=ok, price=price)

    def sent(self, kind):
        return [o for _, o in self.orders if o["do"] == kind]

    def close(self):
        self.ws.close()


def make_bot(tmp_path, port, screen=False, **settings):
    """A whole bot without a window to look at, wired to a port of its own."""
    from cookie_clicker_automation_v1 import bot as bot_module
    from cookie_clicker_automation_v1.inside import InsideGame
    from cookie_clicker_automation_v1.settings import Settings

    tmp_path = Path(tmp_path)
    bot_module.config_folder = lambda: tmp_path
    if not screen:
        bot_module.can_see = lambda: False
    bot_module.game_on_screen = lambda: None
    values = Settings(tmp_path / "settings.json")
    values.change(settings)
    bot = bot_module.Bot(values)
    bot.inside = bot.suite.inside = InsideGame(bot.hear, port, KEY, bot.game_left)
    return bot


def until(check, seconds=8, what="it"):
    end = time.time() + seconds
    while not check():
        if time.time() > end:
            raise AssertionError(f"took too long: {what}")
        time.sleep(0.01)
    return True
