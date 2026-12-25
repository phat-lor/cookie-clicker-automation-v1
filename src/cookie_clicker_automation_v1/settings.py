"""Settings that are saved between runs and can change while the bot is running."""

import json
import re
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .folders import config_folder

FOLDER = config_folder()

# The game ignores clicks less than 20 ms apart, so 45 a second is a safe top speed.
RANGES = {
    "rate": (1, 45),
    "quiet": (0.2, 5),
    "reserve_minutes": (0, 120),
    "hud_scale": (0.8, 1.6),
    "hud_tint": (0, 1),
    "hud_blur": (0, 1),
}
NEVER_SAVED = ("blatant", "blatant_real")
VERSION = 2  # of the file; the first one had no number
HUGE = 1e300
EXTRA_NAME = re.compile(r"(auto|blatant)_[a-z0-9_]{1,40}")
CHOICES = {
    "buying": ("off", "ask", "auto"),
    "hud_theme": ("smoke", "clear", "frost", "honey", "desktop"),
}


@dataclass
class Values:
    start_paused: bool = False
    big_cookie: bool = True
    rate: float = 10
    golden: bool = True
    reindeer: bool = True
    presents: bool = True
    wrath: bool = False
    fortunes: bool = True  # click fortunes in the news ticker
    lumps: bool = True  # harvest sugar lumps once ripe, never spend them
    yield_to_mouse: bool = False
    quiet: float = 0.7
    buying: str = "auto"
    buy_buildings: bool = True
    buy_upgrades: bool = True
    reserve_minutes: float = 0
    ask_big: bool = False  # ask before milestones even when buying is automatic
    lucky_bank: bool = True  # keep enough back for full Lucky cookies once that pays off
    reminders: bool = True
    golden_first: bool = False  # let me click golden cookies, and take them only at the last moment
    alert_golden: bool = False  # tell me when a golden cookie is waiting
    alert_combo: bool = False  # call me when strong effects run together
    blatant: bool = False  # always starts off
    blatant_real: bool = False  # on the real save instead of a copy; asked again every time
    hold_steam: bool = True  # keep achievements from Steam while blatant is on
    extras: dict = field(default_factory=dict)  # values for the suite's own list of features
    hud_theme: str = "smoke"
    hud_scale: float = 1
    hud_tint: float = 0.4
    hud_blur: float = 0.5
    hud_lens: bool = True
    hud_compact: bool = False
    hud_events: bool = True
    hud_flash: bool = True
    hud_hide: bool = False  # while the game is on another workspace
    hud_x: float = -1  # -1 places it under the big cookie
    hud_y: float = -1


class Settings:
    """Attribute access to the values, with checking and saving."""

    def __init__(self, path=FOLDER / "settings.json"):
        self.path = Path(path)
        self.values = Values()
        self.lock = threading.Lock()
        self.kept = {}  # saved values of settings overridden for this run only
        self.problem = ""  # something the player should know about the file
        saved = self._load()
        if saved.get("version") is None:
            saved.pop("hud_hide", None)  # the first version always saved this as on, chosen or not
        for key, value in saved.items():
            if key not in NEVER_SAVED:
                self._apply(key, value)

    def _load(self):
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                return saved
        except OSError:
            return {}
        except ValueError:
            pass
        # Keep a damaged file for the player instead of writing over it.
        aside = self.path.with_name(self.path.name + ".damaged")
        try:
            self.path.replace(aside)
            self.problem = f"Your settings file was damaged, so the defaults are in use. The old one is {aside.name}"
        except OSError:
            self.problem = "Your settings file is damaged, so the defaults are in use"
        return {}

    def __getattr__(self, key):
        return getattr(self.__dict__["values"], key)

    def _apply(self, key, value):
        """Set one value if it makes sense. Returns whether it was accepted."""
        kinds = {f.name: f.type for f in fields(Values)}
        kind = kinds.get(key)
        if kind is bool and isinstance(value, bool):
            pass
        elif kind is float and isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < HUGE:
            low, high = RANGES.get(key, (-1, 100_000))
            value = min(high, max(low, value))
        elif kind is str and value in CHOICES[key]:
            pass
        elif kind is dict and isinstance(value, dict):
            value = self.values.extras | {k: v for k, v in value.items() if self._extra_ok(k, v)}
        else:
            return False
        setattr(self.values, key, value)
        return True

    @staticmethod
    def _extra_ok(name, value):
        simple = isinstance(value, bool) or (isinstance(value, (int, float)) and abs(value) < HUGE)
        return isinstance(name, str) and bool(EXTRA_NAME.fullmatch(name)) and (
            simple or (isinstance(value, str) and len(value) <= 60))

    def change(self, changes):
        """Apply changes from the HUD and save them. Unknown or invalid ones are ignored."""
        with self.lock:
            accepted = [key for key, value in changes.items() if self._apply(key, value)]
            for key in accepted:
                self.kept.pop(key, None)
            if accepted:
                self._save()
        return accepted

    def override(self, key, value):
        """Use a value for this run without saving it."""
        self.kept.setdefault(key, getattr(self.values, key))
        self._apply(key, value)

    def reset(self):
        with self.lock:
            position = self.values.hud_x, self.values.hud_y
            self.values = Values()
            self.values.hud_x, self.values.hud_y = position
            self.kept = {}
            self._save()

    def as_dict(self):
        return asdict(self.values)

    def _save(self):
        try:
            self._write()
        except OSError as problem:  # the change still counts for this run
            self.problem = f"Your settings can't be saved: {problem.strerror or problem}"

    def _write(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        draft = self.path.with_suffix(".tmp")
        values = {k: v for k, v in (self.as_dict() | self.kept).items() if k not in NEVER_SAVED}
        draft.write_text(json.dumps({"version": VERSION} | values, indent=2) + "\n", encoding="utf-8")
        draft.replace(self.path)
