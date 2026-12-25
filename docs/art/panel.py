"""The panel over the cookie planet, for the README: a still and an eight second loop, each dark and light.

    uv run python docs/art/panel.py [still|loop] [--plates FOLDER]

Nothing here is drawn by hand: these are the panel's own pages and its own glass shader, with a made-up game in them.
In the loop a pointer really presses the panel's buttons, and time stands still while a frame is drawn.
With --plates, plate-dark.png and plate-light.png are taken from that folder first (hero.py makes them).
Needs Linux with sway, which runs without a screen here, a graphics card, ImageMagick, and the installed game for the
panel's own pictures.
"""

import argparse
import ctypes
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
PLATES, OUT = HERE / "panel", HERE.parent / "readme"
HUD = HERE.parents[1] / "src/cookie_clicker_automation_v1/hud"
sys.path.insert(0, str(HERE.parents[1] / "src"))
SIZE, SHARP = (1280, 720), 4  # in the panel's own pixels, and how many real ones each of those gets; two by two make one in the end
PAGE = {"dark": (0x0D, 0x11, 0x17), "light": (0xFF, 0xFF, 0xFF)}  # GitHub's page colours

# ---------------------------------------------------------------- a rich game, in the bot's own words


def card(name, group, label, value, progress=None, until=None, tone=None):
    return {"id": name, "group": group, "label": label, "value": value, "progress": progress, "until": until, "tone": tone, "help": ""}


CARDS = [
    card("now_frenzy", "Now", "Frenzy", "production x7", .68, 52.9, "good"),
    card("now_building", "Now", "Building special", "production x3.1", .44, 13.9, "good"),
    card("now_together", "Now", "All together", "x21.7", tone="good"),
    card("golden_next", "Golden cookies", "Next golden cookie", "not yet", .62, 114.9, "wait"),
    card("golden_reindeer", "Golden cookies", "Next reindeer", "not yet", .41, 106.9, "wait"),
    card("golden_bank", "Golden cookies", "Bank for Lucky", "20% of 11.2 quintillion", .198, 4830.9),
    card("golden_tally", "Golden cookies", "Golden cookies caught", "1,204, missed 37"),
    card("goal_building", "Goals", "250 temples", "3 more for 41 quadrillion", .988, None, "good"),
]
LOG = [
    ("21:26", "garden", "New seed: Shimmerlily. That makes 14 of 34"),
    ("21:33", "magic", "Cast Force the Hand of Fate during Frenzy for 63 of 98 magic"),
    ("21:38", "alert", "Big combo running: 5,439 times"),
    ("21:40", "bought", "Bought 12 things, last Prism for 94.1 quadrillion"),
    ("21:44", "golden cookie", "Caught a golden cookie"),
    ("21:45", "bought", "Bought Portal for 88.4 trillion"),
    ("21:46", "reindeer", "Caught a reindeer"),
]


def feature(name, group, label, kind="toggle", default=False, **more):
    return {"id": name, "group": group, "label": label, "type": kind, "default": default, "tier": "autopilot", "help": "", **more}


FEATURES = [
    feature("auto_pop_shiny", "Grandmas", "Pop shiny ones too"),
    feature("auto_seasons", "Seasons", "Work through the seasons"),
    feature("auto_season_home", "Seasons", "Then stay in", "choice", "christmas", options=[
        {"value": name.lower(), "label": name} for name in ("Christmas", "Valentine's day", "Halloween", "Easter", "Business day")]),
    feature("auto_dragon", "Dragon", "Raise the dragon"),
    feature("auto_pet", "Dragon", "Pet the dragon"),
    feature("auto_auras", "Dragon", "Choose its auras",
            help="Picks what bakes most for the way you play now; a change costs one building, which is bought back."),
    feature("auto_lumps", "Sugar lumps", "Spend sugar lumps"),
    feature("auto_heavenly", "Ascension", "Buy heavenly upgrades"),
    feature("auto_slots", "Ascension", "Fill the permanent slots"),
    feature("auto_round_up", "Achievements", "Round up buildings"),
    feature("auto_garden", "Garden", "Tend the garden"),
    feature("auto_market", "Stock market", "Trade stocks"),
    feature("auto_brokers", "Stock market", "Hire brokers"),
    feature("auto_spells", "Grimoire", "Cast spells"),
]
ON = {one["id"]: True for one in FEATURES if one["type"] == "toggle" and one["id"] != "auto_pop_shiny"}
PRESETS = [
    {"id": name, "tier": "autopilot", "label": name, "help": "", "values": ON if name == "Hands off until ascension" else {"auto_pop_shiny": True}}
    for name in ("Helping hand", "Hands off until ascension", "Full autopilot", "Gentle gardener", "Stock trader", "Run all minigames")]


def curve():
    """An hour of cookies per second: purchases lift it step by step, golden cookies make it leap."""
    leaps = ((14, .75, 2.0), (33, .8, 2.5), (47.5, .38, 1.8))
    levels = [(.42 + 1.44 * (i / 59) ** 1.55 + .035 * (i % 9 / 9 - .5)) * (1 + sum(a * math.exp(-((i - c) / w) ** 2) for c, a, w in leaps))
              for i in range(59)]
    return [round(level * 1e15) for level in [*levels, 1.86]]


STATUS = {
    "state": "running", "running": True, "inside": True, "hidden": False, "installed": True, "outdated": False, "rate": 10,
    "bank": 2.21e18, "bank_text": "2.21 quintillion", "cps_text": "1.86 quadrillion", "reminder": None, "area": None, "cookie": None, "on_screen": True,
    "counts": {"big cookie": 223_412, "golden cookie": 84, "reindeer": 57, "present": 9, "wrath cookie": 12, "fortune": 6, "lump": 2, "bought": 318},
    "next": {"name": "Fractal engine", "price_text": "3.84 quintillion", "affordable": False, "progress": .576, "detail": "Ready in about 15 min.", "ask": False},
    "session": {"seconds": 22_340, "earned_text": "41.7 quintillion", "per_hour_text": "6.72 quintillion", "history": curve()},
    "insight": CARDS,
    "suite": {"blatant": False, "sandbox": False, "steam_held": False, "unavailable": {}, "vault": [
        {"id": str(i), "time_text": "Today 15:34", "label": "Kept by you", "cookies_text": "31.6 quadrillion"} for i in range(3)]},
}

# ---------------------------------------------------------------- the panel, on a desktop that nobody sees

SCENE = b"""
import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import "../ui"

Window {
    id: scene
    property string plate
    property point place
    property bool stands: true  // whether the panel is there at all
    property bool awake: false
    property real aside: 0  // the plate moves this far, so that the sun rises between two panels
    readonly property rect far: Qt.rect(aside, height - width * 0.625, width, width * 0.625)  // it keeps its lower edge
    property color page  // GitHub's own, where the plate doesn't reach
    color: page
    flags: Qt.Window | Qt.FramelessWindowHint
    signal said(string line)
    Connections { target: Bot; function onOutgoing(line) { scene.said(line); } }
    function start(art) { Look.art = art; Look.seesGame = true; }
    function hear(line) { Bot.receive(line); }
    function show(page, down) { Stage.go(page); Qt.callLater(Stage.turned, -99); Qt.callLater(() => Stage.turned(down)); }
    function fold(folds) { Stage.folds = JSON.parse(folds); }

    Image { x: scene.far.x; y: scene.far.y; width: scene.far.width; height: scene.far.height; source: scene.plate; mipmap: true; cache: false }
    Loader {
        id: stand
        x: scene.place.x
        y: scene.place.y
        active: scene.awake  // drawings need a window that is on a screen by the time they are made
        visible: scene.stands
        sourceComponent: Item {
            // A second, wider shadow than the panel's own: here it stands in front of a planet and not of a window.
            RectangularShadow {
                anchors.fill: panel
                radius: 28 * panel.zoom
                offset.y: 34 * panel.zoom
                blur: 90 * panel.zoom
                spread: -14
                color: Qt.rgba(0, 0, 0, Look.now.dark ? 0.55 : 0.16)
            }
            Panel {
                id: panel
                morphs: false
                Rectangle { width: 3000; height: 3000; color: scene.page }
                Image {
                    x: scene.far.x - stand.x + 48
                    y: scene.far.y - stand.y + 48
                    width: scene.far.width
                    height: scene.far.height
                    source: scene.plate
                    mipmap: true
                    cache: false
                }
            }
        }
    }

    // A pointer that shows where the mouse is, and a ring that opens where it presses
    property point tip
    property real press: 0  // 0 up, 1 down
    property real ring: 1  // 0 to 1, how far the ring has opened
    readonly property color ink: Look.now.dark ? "#ffffff" : "#1b1e25"
    Rectangle {
        visible: scene.pointer && scene.ring < 1
        x: scene.tip.x - width / 2
        y: scene.tip.y - height / 2
        width: 14 + 44 * scene.ring
        height: width
        radius: width / 2
        color: Qt.rgba(scene.ink.r, scene.ink.g, scene.ink.b, 0.16 * (1 - scene.ring))
        border.width: 2
        border.color: Qt.rgba(scene.ink.r, scene.ink.g, scene.ink.b, 0.85 * (1 - scene.ring))
    }
    property bool pointer: false
    Item {
        visible: scene.pointer
        x: scene.tip.x
        y: scene.tip.y
        scale: 1 - 0.12 * scene.press
        transformOrigin: Item.TopLeft
        layer.enabled: true
        layer.effect: MultiEffect { shadowEnabled: true; shadowBlur: 0.6; shadowVerticalOffset: 3; shadowColor: Qt.rgba(0, 0, 0, 0.55); autoPaddingEnabled: true }
        width: 26
        height: 32
        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                fillColor: scene.ink
                strokeColor: Look.now.dark ? Qt.rgba(0.05, 0.06, 0.09, 0.5) : Qt.rgba(1, 1, 1, 0.9)
                strokeWidth: 1.2
                joinStyle: ShapePath.RoundJoin
                PathSvg { path: "M2.2 2.9C1.8 1.7 2.9 .9 4 1.5L20.8 11.6C22 12.3 21.7 13.9 20.4 14.2L13.6 15.6C13 15.7 12.6 16.1 12.4 16.6L9.6 22.9C9 24.2 7.3 24 6.9 22.7Z" }
            }
        }
    }
}
"""


@contextmanager
def unseen_desktop():
    """sway without a screen, in a folder of its own. Programs started inside find no other display."""
    folder = Path(tempfile.mkdtemp(prefix="panel-art-"))
    (folder / "config").write_text("output HEADLESS-1 resolution 6000x4000\ndefault_border none\nfloating_maximum_size -1 x -1\n")
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "SWAYSOCK", "HYPRLAND_INSTANCE_SIGNATURE"):
        os.environ.pop(name, None)
    os.environ |= {"XDG_RUNTIME_DIR": str(folder), "WLR_BACKENDS": "headless", "WLR_LIBINPUT_NO_DEVICES": "1", "XDG_CONFIG_HOME": str(folder)}
    sway = subprocess.Popen(["sway", "--unsupported-gpu", "-c", folder / "config"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            if any(folder.glob("wayland-?")):
                break
            time.sleep(.1)
        os.environ |= {"WAYLAND_DISPLAY": next(folder.glob("wayland-?")).name, "QT_QPA_PLATFORM": "wayland", "QT_SCALE_FACTOR": str(SHARP),
                       "QT_WAYLAND_DISABLE_WINDOWDECORATION": "1", "QSG_DISTANCEFIELD_ANTIALIASING": "gray", "QSG_FIXED_ANIMATION_STEP": "1"}
        yield
    finally:
        sway.terminate()
        sway.wait()
        shutil.rmtree(folder, ignore_errors=True)


@contextmanager
def time_stands_still():
    """No animation of the panel moves by itself. What this gives moves them on by some milliseconds, however long a frame takes to draw."""
    from PySide6.QtCore import QLibraryInfo

    # Qt has no public way to do this, so it asks the part inside that times all animations.
    library = ctypes.CDLL(QLibraryInfo.path(QLibraryInfo.LibrariesPath) + "/libQt6Core.so.6")
    find, step, go = (getattr(library, "_ZN13QUnifiedTimer" + name) for name in ("8instanceEv", "17setTimingIntervalEi", "21updateAnimationTimersEv"))
    find.restype, step.argtypes, go.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_int], [ctypes.c_void_p]
    clock = find()

    def move_on(time):
        step(clock, round(time))
        go(clock)
        step(clock, 0)

    move_on(0)
    yield move_on
    step(clock, 16)


class Scene:
    def __init__(self, size=SIZE):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickWindow
        from PySide6.QtWidgets import QApplication

        from cookie_clicker_automation_v1.art import find_art
        from cookie_clicker_automation_v1.settings import Values

        self.app = QApplication.instance() or QApplication([])
        QQuickWindow.setDefaultAlphaBuffer(True)  # without it the window may get 16 bit colours, and every soft gradient stripes
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.component.setData(SCENE, QUrl.fromLocalFile(str(HUD / "window/Scene.qml")))
        self.window = self.component.createWithInitialProperties({"width": size[0], "height": size[1]})
        self.window.setMinimumSize(self.window.size())
        self.window.setMaximumSize(self.window.size())
        self.settings = asdict(Values()) | {"wrath": True, "hud_flash": False, "extras": ON}
        self.call("start", find_art().as_uri() + "/")
        self.window.show()
        self.rest(.4)
        self.window.setProperty("awake", True)
        self.call("hear", json.dumps({"catalogue": {"items": FEATURES, "presets": PRESETS}}))
        self.tell()

    def call(self, name, *values):
        from PySide6.QtCore import Q_ARG, QMetaObject

        QMetaObject.invokeMethod(self.window, name, *(Q_ARG("QVariant", value) for value in values))

    def tell(self, news=None, **settings):
        """What the bot would send. The log is there from the start, so nothing in it raises an alert."""
        self.settings |= settings
        events = [{"id": i, "time": at, "kind": kind, "text": text} for i, (at, kind, text) in enumerate(LOG)]
        self.call("hear", json.dumps(STATUS | {"events": events, "settings": self.settings} | (news or {})))

    def rest(self, seconds=.3):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.004)

    def picture(self, wait=True):
        """What the window shows, as numbers from 0 to 1."""
        from PySide6.QtGui import QImage

        for _ in range(2 if wait else 0):
            self.rest()
            self.window.grabWindow()
        image = self.window.grabWindow().convertToFormat(QImage.Format_RGB888)
        rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
        fine = rows[:, :image.width() * 3].reshape(image.height(), image.width(), 3).astype(np.float32) / 255
        return cv2.resize(fine, (image.width() // 2, image.height() // 2), interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------- the pictures

LOOKS = {"dark": {"hud_theme": "clear", "hud_tint": .0, "hud_blur": .1}, "light": {"hud_theme": "frost", "hud_tint": .0, "hud_blur": .1}}
OPEN = {"suite": {"autopilot Grandmas": False, "autopilot Seasons": True, "autopilot Dragon": True}}
DOWN = {"suite": .56}  # past the restore points and the presets, in screenfuls
MIDDLE, SUN = 356, 50  # where the panels' middle is, and how far the plate moves aside


def still(scene, theme, pages):
    """Every page is drawn on its own in front of the plate. What it changes there is put together in the end."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor

    scene.window.setProperty("plate", plate(theme).as_uri())
    scene.window.setProperty("page", QColor(*PAGE[theme]))
    scene.window.setProperty("aside", SUN)
    scene.window.setProperty("stands", False)
    bare = whole = scene.picture()
    scene.window.setProperty("stands", True)
    for page, middle, zoom in pages:
        scene.call("fold", json.dumps(OPEN.get(page, {})))
        scene.tell(hud_scale=zoom, **LOOKS[theme])
        scene.call("show", page, DOWN.get(page, 0))
        scene.window.setProperty("place", QPointF(middle - 163 * zoom, MIDDLE - 272.5 * zoom))
        whole = whole + scene.picture() - bare
    return melt(whole.clip(0, 1), theme)


def melt(picture, theme, width=70):
    """Let the edges end in exactly the colour of the page."""
    height, across = picture.shape[:2]
    y, x = np.mgrid[0:height, 0:across].astype(np.float32)
    edge = np.minimum(np.minimum(x, across - 1 - x), np.minimum(y, height - 1 - y)) / width
    part = np.clip(edge, 0, 1)[..., None]
    part = part * part * (3 - 2 * part)
    return picture * part + np.array(PAGE[theme], np.float32) / 255 * (1 - part)


def bytes_of(picture):
    """A touch of grain, always the same, keeps the soft gradients from showing steps."""
    grain = np.random.default_rng(1).normal(0, .6, picture.shape[:2])[..., None]
    return (picture * 255 + .5 + grain * (picture.max(2, keepdims=True) < .995)).clip(0, 255).astype(np.uint8)


def webp(pixels, quality, *wishes):
    """Through ImageMagick, because it can keep the colours sharp. Without that, soft greys get green and purple stripes."""
    wishes = [word for wish in ("use-sharp-yuv=1", "method=6", *wishes) for word in ("-define", f"webp:{wish}")]
    plain = cv2.imencode(".png", pixels, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes()
    return subprocess.run(["magick", "png:-", *wishes, "-quality", str(quality), "webp:-"], input=plain, capture_output=True, check=True).stdout


def save(picture, path, quality=95, most=700_000):
    """As good as fits."""
    while len(data := webp(bytes_of(picture)[..., ::-1], quality)) > most and quality > 70:
        quality -= 2
    path.write_bytes(data)
    print(f"{path}  {picture.shape[1]} x {picture.shape[0]}, quality {quality}, {len(data) // 1000} KB")


FRESH = {}  # plates straight from the renderer, if there are any


def plate(theme):
    return FRESH.get(theme) or PLATES / f"plate-{theme}.webp"


def take_plates(folder):
    """Use these, and keep small copies of them next to this script."""
    PLATES.mkdir(exist_ok=True)
    for theme in PAGE:
        FRESH[theme] = (folder / f"plate-{theme}.png").resolve()
        (PLATES / f"plate-{theme}.webp").write_bytes(webp(cv2.imread(str(FRESH[theme])), 95))


# ---------------------------------------------------------------- the loop

SECONDS, RATE = 8, 24
CALM = 1.3  # movements take a little longer than in use
ZOOM = 1.2
CORNER = SIZE[0] / 2 - 163 * ZOOM, SIZE[1] / 2 - 272.5 * ZOOM  # of the panel, which is 326 by 545
FAST = 30  # clicks a second that the dial is turned up to

# The hand glides from place to place, or along the dial, and presses there. Times are in seconds.
WAY = [(.15, .75, "handle"), (.95, 1.95, "dial"), (2.9, 3.45, "Suite"), (3.8, 4.25, "switch"), (4.75, 5.15, "Insight"), (6.2, 6.5, "Play"), (6.8, 7.2, "Balanced")]
PRESSES = [(.85, 2.05), (3.52, 3.62), (4.35, 4.45), (5.22, 5.32), (6.57, 6.67), (7.28, 7.36)]

# What the game does meanwhile. The purchase at the end takes the bank back to where the start goes on from.
CATCH, DEER, BUY = 2.35, 5.85, 7.05
PRICE, LUCKY, LEFT = 61.2e6, 3.6e6, 2e6
INCOME = (PRICE - LUCKY) / SECONDS
HAPPENS = [("golden cookie", "Caught a golden cookie"), ("reindeer", "Caught a reindeer"), ("bought", "Bought Temple for 61.2 million")]


def ease(t):
    t = min(1, max(0, t))
    return t * t * t * (t * (6 * t - 15) + 10)


def million(number):
    """Three digits, like the bot writes them."""
    return f"{number / 1e6:.{1 if number >= 1e7 else 2}f} million"


def status(t, pace):
    """What the bot would say at this moment."""
    bank = LEFT + INCOME * ((t - BUY) % SECONDS) + (LUCKY * ease((t - CATCH) / .4) if t < BUY else 0)
    news = HAPPENS + [one for one, when in zip(HAPPENS, (CATCH, DEER, BUY)) if t >= when]
    ready = bank >= PRICE
    golden, deer = t - CATCH, t - DEER
    return {
        "rate": pace, "bank": bank, "bank_text": million(bank), "cps_text": million(INCOME),
        "events": [{"id": 100 + i, "time": "21:46", "kind": kind, "text": text} for i, (kind, text) in enumerate(news)],
        "counts": STATUS["counts"] | {"golden cookie": 84 + (0 <= golden < 3)},
        "next": {"name": "Temple", "price_text": million(PRICE), "affordable": ready, "progress": min(1, bank / PRICE), "ask": False,
                 "detail": "Adds 126,000 a second. Pays off in 8.1 min." if ready else f"Ready in about {max(1, round((PRICE - bank) / INCOME))} s."},
        "insight": [
            card("now_frenzy", "Now", "Frenzy", "production x7", .68 - t / 77, 52.9 - t, "good"),
            card("now_building", "Now", "Building special", "production x3.1", .74 - t / 30, 22.3 - t, "good"),
            card("now_together", "Now", "All together", "x21.7", tone="good"),
            card("golden_next", "Golden cookies", "Next golden cookie", "not yet", golden / 300, 300 - golden, "wait"),
            card("golden_reindeer", "Golden cookies", "Next reindeer", "any moment", 1, 48 - t, "good") if deer < 0 else
            card("golden_reindeer", "Golden cookies", "Next reindeer", "not yet", deer / 180, 180 - deer, "wait"),
            card("golden_tally", "Golden cookies", "Golden cookies caught", "1,204, missed 37"),
            card("goal_building", "Goals", "10 temples", "2 more for 132 million", .8, None, "good"),
            card("goal_next", "Goals", "Bake 1 billion", "314 million to go", .686, 43.6),
        ],
    }


class Film:
    def __init__(self, scene):
        self.scene, self.window = scene, scene.window
        self.pace, self.features, self.down = 10, dict(ON, auto_auras=False), False
        self.window.said.connect(self.hear)
        self.places = self.look_around()

    def hear(self, line):
        """The panel asks for something: do what the bot would do."""
        asked = json.loads(line).get("set", {})
        self.features |= asked.pop("extras", {})
        self.scene.settings |= asked

    def look_around(self):
        """Open every page once to see where things are."""
        places = {}
        for page, labels in (("insight", ()), ("suite", ("Choose its auras",)), ("main", ("Suite", "Insight", "Play", "Balanced"))):
            self.scene.call("show", page, DOWN.get(page, 0))
            self.scene.rest(.8)
            places |= {label: self.find(label) for label in labels}
        for tab in ("Suite", "Insight", "Play"):
            places[tab] = places[tab][0] + 3, places[tab][1] - 7  # between the drawing and the word
        places["switch"] = CORNER[0] + 270 * ZOOM, places["Choose its auras"][1] + 2
        places["Balanced"] = places["Balanced"][0] + 14, places["Balanced"][1] + 5
        return places

    def find(self, text):
        from PySide6.QtCore import QPointF

        waiting = [self.window.contentItem()]
        for item in waiting:
            if item.inherits("QQuickText") and item.property("text") == text:
                middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
                return middle.x(), middle.y()
            waiting += [child for child in item.childItems() if child.isVisible()]
        raise LookupError(text)

    def on_dial(self, pace):
        angle = math.radians(-140 + 280 * (pace - 1) / 44)
        return CORNER[0] + (86 + 59 * math.sin(angle)) * ZOOM, CORNER[1] + (82 - 59 * math.cos(angle)) * ZOOM

    def hand(self, t):
        x, y = self.places["Balanced"]
        for start, end, goal in WAY:
            part = ease((t - start) / (end - start))
            if goal == "dial" and part:
                x, y = self.on_dial(10 + (FAST - 10) * part)
            elif goal != "dial":
                to = self.on_dial(10) if goal == "handle" else self.places[goal]
                across, down, bend = to[0] - x, to[1] - y, .09 * math.sin(math.pi * part)  # hands move in slight arcs
                x, y = x + across * part + down * bend, y + down * part - across * bend
        return x, y

    def go_to(self, t):
        """Bring the hand and the news to this moment."""
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtTest import QTest

        x, y = self.hand(t)
        at = QPoint(round(x), round(y))
        QTest.mouseMove(self.window, at)
        down = any(start <= t < end for start, end in PRESSES)
        if down != self.down:
            (QTest.mousePress if down else QTest.mouseRelease)(self.window, Qt.LeftButton, pos=at)
        self.down = down
        pressed = max((start for start, _ in PRESSES if start <= t), default=-9)
        lifted = max((end for _, end in PRESSES if end <= t), default=-9)
        self.window.setProperty("tip", QPointF(x, y))
        self.window.setProperty("ring", min(1, 1 - (1 - min(1, (t - pressed) / .5)) ** 3))
        self.window.setProperty("press", ease((t - pressed) / .08) if down else 1 - ease((t - lifted) / .15))
        if t >= PRESSES[3][1] + .3:
            self.features["auto_auras"] = False  # out of sight, for the next time round
        self.pace += (self.scene.settings["rate"] - self.pace) * .3
        self.scene.tell(status(t, self.pace), extras=self.features)


def film(folder, theme):
    """All frames as pictures."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor

    scene = Scene()
    for name, value in (("page", QColor(*PAGE[theme])), ("plate", plate(theme).as_uri()), ("aside", 74), ("place", QPointF(*CORNER))):
        scene.window.setProperty(name, value)
    scene.call("fold", json.dumps(OPEN["suite"]))
    scene.tell(status(0, 10), hud_scale=ZOOM, **LOOKS[theme])
    scene.rest(.5)
    actor = Film(scene)
    scene.window.setProperty("pointer", True)
    actor.go_to(0)
    scene.rest(1)
    scene.settings["hud_flash"] = True  # from here on things move
    with time_stands_still() as move_on:
        for number in range(SECONDS * RATE):
            actor.go_to(number / RATE)
            scene.rest(.02)
            move_on(1000 / RATE / CALM)
            frame = bytes_of(melt(scene.picture(wait=False), theme, width=36))
            cv2.imwrite(f"{folder}/{number:04}.png", frame[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 1])
    scene.window.close()


TILE = 16


def chunk(name, data):
    """One part of a WebP file."""
    return name + struct.pack("<I", len(data)) + data + b"\0" * (len(data) % 2)


def three(number):
    return number.to_bytes(3, "little")


def pieces(folder):
    """What is new in each frame: left, top, the pixels, and how many milliseconds it stays. Tiles that stay as they are are see-through."""
    sent, found = None, []
    for number, file in enumerate(sorted(Path(folder).glob("*.png"))):
        new = cv2.imread(str(file)).astype(np.int16)
        height, across = new.shape[:2]
        stays = round((number + 1) * 1000 / RATE) - round(number * 1000 / RATE)
        change = np.abs(new - sent).max(2) if number else np.full((height, across), 255)
        tiles = change.reshape(height // TILE, TILE, across // TILE, TILE)
        fresh = (tiles.max((1, 3)) > 1) | (tiles.mean((1, 3)) > .25)
        if not fresh.any():
            found[-1][3] += stays
            continue
        # Colours are stored at half the size and bleed a little, so the see-through tiles next to new ones keep theirs.
        close = cv2.dilate(fresh.astype(np.uint8), np.ones((3, 3), np.uint8))
        mask, close = (tiles.repeat(TILE, 0).repeat(TILE, 1) for tiles in (fresh, close))
        sent = np.where(mask[..., None], new, sent) if number else new
        rows, columns = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
        part = np.s_[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
        found.append([int(columns[0]), int(rows[0]), np.dstack([new * close[..., None], mask * 255])[part].astype(np.uint8), stays])
    return found


def cut(folder, path, quality=94):
    """Join the frames to an animated WebP. Each one brings only the tiles that changed since they were last sent.

    ffmpeg does this too, but it leaves out changes of a shade or two, and in soft glass those add up to patches.
    """
    found = pieces(folder)
    with ThreadPoolExecutor(4) as pool:  # the filter would smear the edges of the tiles
        files = list(pool.map(lambda piece: webp(piece[2], quality, "filter-strength=0", "exact=true"), found))
    height, across = found[0][2].shape[:2]
    body = b"WEBP" + chunk(b"VP8X", bytes([0x12, 0, 0, 0]) + three(across - 1) + three(height - 1)) + chunk(b"ANIM", bytes(6))
    for (left, top, pixels, stays), file in zip(found, files):
        picture, at = b"", 12
        while at < len(file):  # leave out the header it has as a file of its own
            end = at + 8 + (int.from_bytes(file[at + 4:at + 8], "little") + 1) // 2 * 2
            picture += file[at:end] if file[at:at + 4] in (b"ALPH", b"VP8 ") else b""
            at = end
        place = three(left // 2) + three(top // 2) + three(pixels.shape[1] - 1) + three(pixels.shape[0] - 1)
        body += chunk(b"ANMF", place + three(stays) + b"\0" + picture)
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    print(f"{path}  {across} x {height}, {SECONDS} s, quality {quality}, {len(body) // 1000} KB")


PAGES = [("suite", 640 - 403, .97), ("main", 640, 1.09), ("insight", 640 + 403, .97)]  # page, middle, size

if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ask.add_argument("what", nargs="?", choices=("still", "loop"), default="still")
    ask.add_argument("--plates", type=Path, help="folder with plate-dark.png and plate-light.png")
    ask.add_argument("--out", type=Path, default=OUT)
    options = ask.parse_args()
    if options.plates:
        take_plates(options.plates)
    if options.what == "loop":
        SHARP = 2
    with unseen_desktop():
        if options.what == "loop":
            for theme, name in (("dark", "3-panel-loop.webp"), ("light", "3-panel-loop-light.webp")):
                with tempfile.TemporaryDirectory() as folder:
                    film(folder, theme)
                    cut(folder, options.out / name)
                    first = webp(cv2.imread(f"{folder}/0000.png"), 90)  # for readers who asked for less motion
                (options.out / f"3-panel-still-{theme}.webp").write_bytes(first)
        else:
            scene = Scene()
            for theme in PAGE:
                save(still(scene, theme, PAGES), options.out / f"3-panel-{theme}.webp")
