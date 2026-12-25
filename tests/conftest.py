"""Lets the tests run on computers without the game, and on Windows and Mac, which don't use every package."""

import atexit
import importlib.util
import os
import shutil
import tempfile

import pytest

# Keep tests away from the player's own settings and key. This has to happen before the package loads.
os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cc-test-config-")
atexit.register(shutil.rmtree, os.environ["APPDATA"], ignore_errors=True)

from cookie_clicker_automation_v1 import art

# The player may well be playing while the tests run. No test may find their game on the screen and click in it.
# A test that starts the program by itself has to take DISPLAY out of its environment as well.
if importlib.util.find_spec("Xlib"):
    from cookie_clicker_automation_v1 import window

    window.WINDOW_CLASS = "no game in the tests"

find_app = art.find_app
NEED_OPENCV = ["test_buyer.py", "test_moving.py", "test_store.py", "test_vision.py"]
collect_ignore = [] if importlib.util.find_spec("cv2") else NEED_OPENCV


def find_or_skip(folders=None):
    try:
        return find_app(folders)
    except SystemExit:
        if folders is None:
            pytest.skip("needs the installed game", allow_module_level=True)
        raise


art.find_app = find_or_skip
