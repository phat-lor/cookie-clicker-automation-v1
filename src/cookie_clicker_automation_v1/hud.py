"""Start the on-screen HUD: an overlay in Quickshell where that works, a window of its own elsewhere."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from .folders import config_folder
from .link import socket_path

WINDOW_CLASS = "steam_app_1454400"
THEME_FOLDERS = ("~/.local/state/omarchy/current/theme", "~/.config/omarchy/current/theme")
# Wayland desktops with a layer shell, which an overlay needs. GNOME has none.
LAYER_SHELL_DESKTOPS = {"hyprland", "sway", "niri", "river", "wayfire", "labwc", "cosmic", "kde"}


def desktop_colours():
    """The desktop theme's colours in the HUD's roles, or None if there is no Omarchy theme."""
    for folder in THEME_FOLDERS:
        try:
            c = tomllib.loads((Path(folder).expanduser() / "colors.toml").read_text(encoding="utf-8"))
            return {"tint": c["background"], "ink": c["foreground"], "soft": c["light_foreground"],
                    "hot": c["accent"], "onHot": c["darker_background"]}
        except (OSError, KeyError, ValueError):
            continue
    return None


def has_layer_shell():
    if sys.platform != "linux" or not os.environ.get("WAYLAND_DISPLAY"):
        return False
    names = os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    return "HYPRLAND_INSTANCE_SIGNATURE" in os.environ or not LAYER_SHELL_DESKTOPS.isdisjoint(names)


def has_pyside():
    try:
        return importlib.util.find_spec("PySide6.QtQuick") is not None
    except ImportError:
        return False


def hud_command():
    """The program that shows the HUD on this desktop, or None if there is none."""
    quickshell = shutil.which("quickshell") if has_layer_shell() else None
    if quickshell:
        return [quickshell, "-p", str(Path(__file__).parent / "hud")]
    if has_pyside():
        return [sys.executable, "-m", f"{__package__}.window_hud"]
    return None


def start_hud(art):
    """Open the HUD. Returns its process, or None if neither Quickshell nor PySide6 can show it."""
    command = hud_command()
    if command is None:
        return None
    env = os.environ | {
        "COOKIE_HUD_SOCKET": str(socket_path()),
        "COOKIE_HUD_ART": Path(art).resolve().as_uri() + "/",
        "COOKIE_HUD_DESKTOP": json.dumps(desktop_colours()),
        "COOKIE_HUD_KEEP": (config_folder() / "hud.ini").as_uri(),  # which groups are open, and what is pinned
    }
    # On Windows, Python would open a console window of its own.
    hidden = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.Popen(command, env=env, creationflags=hidden, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def game_on_screen():
    """Whether the game's workspace is showing. None where that can't be told, which is anywhere but Hyprland."""
    hyprctl = shutil.which("hyprctl") if sys.platform == "linux" else None
    if hyprctl is None:
        return None
    try:
        clients, monitors = (
            json.loads(subprocess.check_output([hyprctl, what, "-j"], timeout=1, stderr=subprocess.DEVNULL))
            for what in ("clients", "monitors"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    showing = {m[kind].get("id") for m in monitors for kind in ("activeWorkspace", "specialWorkspace")}
    places = [c["workspace"].get("id") for c in clients if c["class"] == WINDOW_CLASS and c["mapped"]]
    return any(place in showing for place in places) if places else None
