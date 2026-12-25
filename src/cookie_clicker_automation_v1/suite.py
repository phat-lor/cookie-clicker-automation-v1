"""The suite's own features: autopilot, blatant mode, restore points and insight.

The mod inside the game offers them as a catalogue. This keeps track of what is on offer
and what is on, and passes the player's choices along.
"""

import time

from .numbers import short

OFF = {"blatant": False, "blatant_real": False}  # playing for real is a new decision every time
SENT = ("blatant", "blatant_real", "hold_steam", "extras")
PATIENCE = 15  # seconds for the game to switch, because it can hang for a moment just then
BREAK = 5  # seconds that a break in the connection may last; the mod keeps the copy for as long


class Suite:
    def __init__(self, settings, inside):
        self.settings, self.inside = settings, inside
        self.catalogue = {"items": [], "presets": []}
        self.catalogue_number = 0  # goes up when the catalogue changes
        self.now = {}
        self.cards = []
        self.sent = None  # (connection number, values) the mod was last told
        self.running = True
        self.wanted_since = None  # since when blatant mode is wanted without being on
        self.left_at = None  # when the game went away while blatant mode was on

    def hear(self, message):
        """Take in news from the mod. Returns whether it was about the suite."""
        kind = message.get("type")
        if kind == "catalogue":
            self.catalogue = {key: message.get(key) or [] for key in ("items", "presets")}
            self.catalogue_number += 1
        elif kind == "suite":
            self.now = message
        elif kind == "insight":
            self.cards = message.get("cards") or []
        else:
            return False
        return True

    def forget(self):
        """The game has gone, perhaps only for a moment."""
        self.now, self.cards, self.sent = {}, [], None
        self.left_at = time.monotonic() if self.settings.blatant else None

    def wait_for_return(self):
        """While the game is away. After more than a short break blatant mode never comes back by itself."""
        if self.left_at and time.monotonic() - self.left_at > BREAK:
            self.left_at = None
            self.settings.change(OFF)

    def sync(self, running=True):
        """Tell the mod about the player's choices when they, or the connection, are new.

        While paused every feature is held, but the sandbox stays: pausing never throws anyone out of it.
        """
        self.running, self.left_at = running, None
        self.drop_refused()
        values = {key: getattr(self.settings, key) for key in SENT}
        values["extras"] = dict(values["extras"]) if running else {}
        values["paused"] = not running  # this also ends a one-off job that is still going on
        news = self.inside.number, values
        if news != self.sent and self.inside.order(do="suite", values=values):
            self.sent = news

    @property
    def blatant_now(self):
        """What the game itself last said."""
        return bool(self.inside.latest.get("blatant"))

    @property
    def unsettled(self):
        """Between the player's choice and the moment the game has switched, any plan is for the wrong game."""
        return self.blatant_now != self.settings.blatant

    def drop_refused(self):
        """The mod can turn blatant mode down, or leave it. Then the switch goes off as well,
        or it would come on by itself some time later."""
        now, refused = time.monotonic(), self.inside.latest.get("asked") and not self.blatant_now
        if not self.settings.blatant or self.blatant_now:
            self.wanted_since = None
        elif refused and self.sent and self.sent[1]["blatant"]:
            self.settings.change(OFF)
        elif self.wanted_since is None:
            self.wanted_since = now
        elif now - self.wanted_since > PATIENCE:
            self.settings.change(OFF)

    def act(self, name, value=None):
        """Do a one-off action, if the mod offers it."""
        offered = any(item.get("id") == name and item.get("type") == "action" for item in self.catalogue["items"])
        if offered:
            self.sync(self.running)  # a choice the action uses has to arrive before it
        return offered and self.inside.order(do="act", id=name, value=value)

    def vault(self, what, name=None):
        return what in ("keep", "restore") and self.inside.order(do="vault", what=what, id=name)

    @property
    def sandboxed(self):
        """Whether to treat this as a copy of the save when counting. The news about it can be late, so what was
        asked for counts too. The player is only ever told what the game has confirmed, see `status`."""
        copy = not self.settings.blatant_real and (self.settings.blatant or self.blatant_now)
        return bool(self.now.get("sandbox") or copy)

    @property
    def cheating(self):
        """Whether anything that happens now is the work of blatant mode, on a copy or for real."""
        return self.sandboxed or self.blatant_now or self.settings.blatant

    def status(self):
        return {
            "blatant": bool(self.now.get("blatant")),
            "sandbox": bool(self.now.get("sandbox")),  # only what the game has confirmed
            "steam_held": bool(self.now.get("steam_held")),
            "unavailable": self.now.get("unavailable") or {},
            "vault": [
                {"id": point.get("id"), "label": point.get("label", ""),
                 "time_text": say_when(point.get("time", 0) / 1000), "cookies_text": short(point.get("cookies") or 0)}
                for point in self.now.get("vault") or []
            ],
        }


def say_when(moment, now=None):
    """'Today 10:42', 'Yesterday 18:03' or '21 Dec 09:15'."""
    now = time.time() if now is None else now
    then, clock = time.localtime(moment), time.strftime("%H:%M", time.localtime(moment))
    for name, back in (("Today", 0), ("Yesterday", 86400)):
        if time.localtime(now - back)[:3] == then[:3]:
            return f"{name} {clock}"
    return f"{then.tm_mday} {time.strftime('%b', then)} {clock}"
