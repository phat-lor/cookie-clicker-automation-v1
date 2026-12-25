"""Find the Steam game's window, take pictures of it, and send it clicks.

Clicks are X11 events addressed to the game window only, so the real mouse
cursor never moves and other windows never receive them.
"""

import time

import numpy as np
from Xlib import X, display, error
from Xlib.protocol import event

WINDOW_CLASS = "steam_app_1454400"
STRIP = 2_400_000  # bytes


class GameWindow:
    """One X11 connection to the game. Use a separate instance per thread."""

    def __init__(self):
        self.display = display.Display()
        self.display.set_error_handler(lambda *_: None)
        self.root = self.display.screen().root
        self.window = None
        self._pointer = None
        self._pointer_moved_at = 0.0

    def find(self):
        """Look the window up again. Returns True if the game is on screen."""
        self.window = None
        for child in self.root.query_tree().children:
            try:
                # The game also owns a hidden helper window; skip it.
                if child.get_attributes().map_state != X.IsViewable:
                    continue
                if WINDOW_CLASS in (child.get_wm_class() or ()) and child.get_geometry().width > 400:
                    self.window = child
                    return True
            except error.XError:
                continue
        return False

    def title(self):
        """The window title, which holds the live cookie count."""
        if self.window is None:
            return ""
        try:
            value = self.window.get_full_property(self.display.intern_atom("_NET_WM_NAME"), X.AnyPropertyType)
        except error.XError:
            return ""
        return value.value.decode("utf-8", "replace") if value and isinstance(value.value, bytes) else ""

    def area(self):
        """Position and size on the desktop as (x, y, width, height), or None."""
        if self.window is None:
            return None
        try:
            origin = self.root.translate_coords(self.window, 0, 0)
            size = self.window.get_geometry()
        except error.XError:
            return None
        return origin.x, origin.y, size.width, size.height

    def capture(self):
        """Return the window as a BGR image, or None if it can't be read right now."""
        if self.window is None and not self.find():
            return None
        try:
            size = self.window.get_geometry()
            pixels = np.empty((size.height, size.width, 4), np.uint8)
            # The connection gets much slower with the size of an answer, so ask for a strip at a time. In a wide window
            # that takes 30 milliseconds instead of 330.
            rows = max(1, STRIP // (size.width * 4))
            for top in range(0, size.height, rows):
                strip = pixels[top : top + rows]
                image = self.window.get_image(0, top, size.width, len(strip), X.ZPixmap, 0xFFFFFFFF)
                strip[:] = np.frombuffer(image.data, np.uint8).reshape(strip.shape)
        except (error.XError, ValueError):  # ValueError: it was closed or resized meanwhile
            self.window = None
            return None
        return pixels[:, :, :3].copy()

    def hover(self, x, y):
        """Tell the game the mouse is at this point, without clicking."""
        return self._send(x, y, ((event.MotionNotify, 0, 0),))

    def click(self, x, y):
        """Click a point given in window coordinates."""
        return self._send(x, y, (
            (event.MotionNotify, 0, 0),
            (event.ButtonPress, 0, 1),
            (event.ButtonRelease, X.Button1Mask, 1),
        ))

    def _send(self, x, y, steps):
        window = self.window
        if window is None:
            return False
        try:
            origin = self.root.translate_coords(window, 0, 0)
        except error.XError:
            self.window = None
            return False
        x, y = int(x), int(y)
        for kind, state, button in steps:
            window.send_event(
                kind(
                    time=X.CurrentTime, root=self.root, window=window, child=X.NONE,
                    same_screen=1, state=state, detail=button,
                    root_x=origin.x + x, root_y=origin.y + y, event_x=x, event_y=y,
                ),
                event_mask=0,
                propagate=False,
            )
        self.display.flush()
        return True

    def player_is_busy(self, quiet_seconds):
        """True while the player holds the mouse button in the game, or moved the mouse there
        less than `quiet_seconds` ago. With 0, only the button counts."""
        if self.window is None:
            return False
        try:
            p = self.window.query_pointer()
            size = self.window.get_geometry()
        except error.XError:
            self.window = None
            return False
        now = time.monotonic()
        position = (p.root_x, p.root_y)
        inside = 0 <= p.win_x < size.width and 0 <= p.win_y < size.height
        if self._pointer is not None and position != self._pointer and inside:
            self._pointer_moved_at = now
        self._pointer = position
        return inside and (bool(p.mask & X.Button1Mask) or now - self._pointer_moved_at < quiet_seconds)
