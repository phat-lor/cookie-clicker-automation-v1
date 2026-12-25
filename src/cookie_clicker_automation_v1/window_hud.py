"""The HUD in a small window of its own, for Windows, Mac and Linux desktops without a layer shell.

Run it with: python -m cookie_clicker_automation_v1.window_hud
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QCursor, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow

from .link import dial, socket_path

MAIN = Path(__file__).parent / "hud/window/Main.qml"
NAME = "Cookie Clicker"
TRIES = 6  # half a second apart, before deciding that the bot has gone
WRAP = 100_000  # places left of or above the main screen are saved as this much more


class Host(QObject):
    """Carries messages between the bot and the HUD."""

    heard = Signal(str)
    alerted = Signal(str)
    gone = Signal()

    def __init__(self, path):
        super().__init__()
        self.path = path
        self.socket = None

    def start(self):
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        missed = 0
        while missed < TRIES:
            missed += 1
            try:
                with dial(self.path) as s:
                    s.settimeout(5)
                    self.socket = s
                    for line in s.makefile("r", encoding="utf-8", errors="replace"):
                        missed = 0
                        self.heard.emit(line)
            except OSError:
                pass
            except RuntimeError:
                return  # the window has closed
            self.socket = None
            time.sleep(0.5)
        self.gone.emit()

    @Slot(str)
    def send(self, line):
        try:
            if self.socket:
                self.socket.sendall(line.encode() + b"\n")
        except OSError:
            pass  # listen() notices as well and connects again

    def stop_everything(self):
        self.send(json.dumps({"set": {"blatant": False}}))
        self.send(json.dumps({"do": "pause"}))


class Place(QObject):
    """Keeps the window where the player put it, and on a screen they can see."""

    left_at = Signal(int, int, name="leftAt")

    def __init__(self):
        super().__init__()
        self.window = None
        self.saved = (-1, -1)  # negative for "not placed yet"
        self.grip = self.start = None
        self.pulling = False

    def look_after(self, window):
        self.window = window
        app = QGuiApplication.instance()
        for screen in app.screens():
            screen.availableGeometryChanged.connect(self.fit_soon)
        app.screenAdded.connect(self.screen_added)
        app.screenRemoved.connect(self.fit_soon)
        app.primaryScreenChanged.connect(self.fit_soon)
        self.fit()

    def screen_added(self, screen):
        screen.availableGeometryChanged.connect(self.fit_soon)
        self.fit_soon()

    def fit_soon(self, *_):
        """The system moves windows about for a moment when screens change."""
        QTimer.singleShot(500, self, self.fit)

    @Slot(float, float)
    def put(self, x, y):
        if (x, y) != self.saved:
            self.saved = (x, y)
            self.fit()

    @Slot()
    def fit(self):
        """Go to the saved place, or as near to it as the screens allow. The saved place stays as it is,
        so the panel returns when a screen that was gone does."""
        if not self.window:
            return
        size, home = self.window.size(), QGuiApplication.primaryScreen()
        x, y = (round(v) - WRAP if v > WRAP / 2 else round(v) for v in self.saved)
        placed = min(self.saved) >= 0
        screen = shows_most(QRect(QPoint(x, y), size)) if placed else home
        room = (screen or home).availableGeometry()
        if not placed:
            x, y = room.right() - size.width() - 24, room.top() + 60
        spot = QPoint(max(room.left() + 4, min(room.right() - size.width() - 4, x)),
                      max(room.top() + 4, min(room.bottom() - size.height() - 4, y)))
        self.window.setProperty("tallest", room.height())
        if spot != self.window.position():
            self.window.setPosition(spot)

    def come_back(self):
        self.saved = (-1, -1)
        self.fit()
        self.left_at.emit(-1, -1)
        self.window.raise_()

    # Dragging. The window follows the pointer itself, so it works the same way everywhere.

    @Slot()
    def grab(self):
        self.start, self.pulling = QCursor.pos(), False
        self.grip = self.start - self.window.position()

    @Slot()
    def pull(self):
        here = QCursor.pos()
        on_wayland = QGuiApplication.platformName() == "wayland"
        if not self.pulling:
            if (here - self.start).manhattanLength() < 5 and not on_wayland:
                return
            self.pulling = True
            if on_wayland:
                self.window.startSystemMove()  # only the desktop itself can move a window there
        if not on_wayland:
            self.window.setPosition(here - self.grip)

    @Slot()
    def drop(self):
        if self.pulling and QGuiApplication.platformName() != "wayland":
            x, y = (v if v >= 0 else v + WRAP for v in self.window.position().toTuple())
            self.saved = (x, y)
            self.left_at.emit(x, y)
        self.pulling = False


def shows_most(box):
    """The screen that shows most of this box, or None if none of them does."""
    def shown(screen):
        common = screen.geometry() & box
        return max(0, common.width()) * max(0, common.height())

    best = max(QGuiApplication.screens(), key=shown)
    return best if shown(best) else None


class Curtain(QObject):
    """Keeps the window out of sight until its second frame, because the first can flash up white."""

    def __init__(self, window):
        super().__init__(window)
        self.window, self.frames = window, 0
        self.patience = QTimer(self, singleShot=True, interval=1000)  # some systems don't draw what can't be seen
        self.patience.timeout.connect(self.lift)
        window.visibleChanged.connect(self.changed)
        window.frameSwapped.connect(self.drawn)

    def changed(self, visible):
        if visible:
            self.frames = 0
            show_native(self.window, False)
            above_games(self.window)
            self.patience.start()

    def drawn(self):
        self.frames += 1
        if self.frames == 2:
            self.lift()

    def lift(self):
        if self.patience.isActive() or self.frames < 2:
            self.frames = 2
            self.patience.stop()
            above_games(self.window)
            show_native(self.window, True)


def show_native(window, shown):
    """Hide a window from the player while it goes on drawing, or show it again."""
    if sys.platform == "win32":
        import ctypes

        cloaked = ctypes.c_int(not shown)
        handle = ctypes.c_void_p(int(window.winId()))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 13, ctypes.byref(cloaked), 4)  # 13: DWMWA_CLOAK
    elif QGuiApplication.platformName() in ("cocoa", "xcb"):
        window.setOpacity(1 if shown else 0)


def above_games(window):
    """On a Mac, let the panel stand above full-screen games, without making this the active app.

    The system has no other way than its own Objective-C calls. Python can make those by itself, so this
    needs no extra package, and it asks for no permission.
    """
    if QGuiApplication.platformName() != "cocoa":
        return
    from ctypes import CDLL, CFUNCTYPE, c_bool, c_char_p, c_long, c_ulong, c_void_p

    objc = CDLL("/usr/lib/libobjc.A.dylib")
    for look_up in (objc.sel_registerName, objc.objc_getClass):
        look_up.restype, look_up.argtypes = c_void_p, [c_char_p]

    def tell(who, what, *values, gives=None, takes=()):
        call = CFUNCTYPE(gives, c_void_p, c_void_p, *takes)(("objc_msgSend", objc))
        return call(who, objc.sel_registerName(what), *values)

    panel = tell(int(window.winId()), b"window", gives=c_void_p)
    kind = objc.objc_getClass(b"NSPanel")
    if not panel or not tell(panel, b"isKindOfClass:", kind, gives=c_bool, takes=[c_void_p]):
        return
    app = tell(objc.objc_getClass(b"NSApplication"), b"sharedApplication", gives=c_void_p)
    tell(app, b"setActivationPolicy:", 1, gives=c_bool, takes=[c_long])  # an accessory: no Dock icon
    style = tell(panel, b"styleMask", gives=c_ulong)
    tell(panel, b"setStyleMask:", style | 1 << 7, takes=[c_ulong])  # a click doesn't activate us
    spaces = tell(panel, b"collectionBehavior", gives=c_ulong)
    spaces &= ~(1 << 1 | 1 << 7 | 1 << 9)  # moves to the active space, has or refuses its own full screen
    tell(panel, b"setCollectionBehavior:", spaces | 1 << 0 | 1 << 8, takes=[c_ulong])  # in all spaces, beside full screens
    tell(panel, b"setHidesOnDeactivate:", False, takes=[c_bool])
    tell(panel, b"setLevel:", 1000, takes=[c_long])  # as high as a screen saver


class Tray(QObject):
    """An icon beside the clock: it shows alerts, brings the panel back and stops everything."""

    def __init__(self, host, place, icon):
        super().__init__()
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

        self.icon = None
        if icon.isNull() or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.menu = QMenu()
        self.menu.addAction("Bring the panel back", place.come_back)
        self.menu.addAction("Stop everything", host.stop_everything)
        self.menu.addSeparator()
        self.menu.addAction("Quit", lambda: host.send(json.dumps({"do": "quit"})))
        self.icon = QSystemTrayIcon(icon)
        self.icon.setToolTip("Cookie Clicker Automation v1")
        self.icon.setContextMenu(self.menu)
        self.icon.show()

    @Slot(str)
    def alert(self, text):
        stay = 6000 + 90 * len(text)  # milliseconds, with time to read all of it
        # The text is always an argument of its own and never part of a command line.
        if sys.platform == "darwin":  # the tray can't show messages for programs that aren't Mac apps
            script = ("on run argv", f'display notification (item 1 of argv) with title "{NAME}"', "end run")
            run_quietly("osascript", *(part for line in script for part in ("-e", line)), text)
        elif self.icon:
            self.icon.showMessage(NAME, text, self.icon.icon(), stay)
        else:
            run_quietly("notify-send", f"--app-name={NAME}", f"--expire-time={stay}", "--", NAME, text)


def run_quietly(program, *arguments):
    if found := shutil.which(program):
        subprocess.Popen([found, *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def choose_platform():
    """On Wayland a window can't stay on top or remember its place, but through XWayland it can."""
    if sys.platform == "linux" and os.environ.get("DISPLAY"):
        if os.environ.get("QT_QPA_PLATFORM", "wayland").startswith("wayland"):
            os.environ["QT_QPA_PLATFORM"] = "xcb;wayland"
    elif sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("cookie-clicker-automation-v1")  # our own icon


def open_window(host, place, art="", desktop=None, keep=""):
    """Load the HUD. Returns its engine, which has to be kept, and its window."""
    # Letters on glass need plain smoothing. The coloured kind leaves fringes where the background shows through.
    os.environ.setdefault("QSG_DISTANCEFIELD_ANTIALIASING", "gray")
    QQuickWindow.setDefaultAlphaBuffer(True)
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"host": host, "place": place, "art": art, "desktop": desktop, "keep": keep})
    engine.load(QUrl.fromLocalFile(str(MAIN)))
    window = engine.rootObjects()[0] if engine.rootObjects() else None
    if window:
        window.setProperty("_q_showWithoutActivating", True)  # leave the keyboard with the game
        Curtain(window)
        place.look_after(window)
    return engine, window


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    choose_platform()
    from PySide6.QtWidgets import QApplication  # only the tray icon needs it

    app = QApplication([sys.argv[0]])
    app.setApplicationName("cookie-clicker-automation-v1")
    art = os.environ.get("COOKIE_HUD_ART", "")
    icon = QIcon(QUrl(art + "perfectCookie.png").toLocalFile()) if art else QIcon()
    app.setWindowIcon(icon)
    host = Host(Path(os.environ.get("COOKIE_HUD_SOCKET") or socket_path()))
    host.gone.connect(app.quit)
    place = Place()
    desktop = json.loads(os.environ.get("COOKIE_HUD_DESKTOP") or "null")
    engine, window = open_window(host, place, art, desktop, os.environ.get("COOKIE_HUD_KEEP", ""))
    if window is None:
        return 1
    tray = Tray(host, place, icon)
    host.alerted.connect(tray.alert)
    host.start()
    code = app.exec()
    del window, engine  # before the app goes, or Qt complains
    return code


if __name__ == "__main__":
    sys.exit(main())
