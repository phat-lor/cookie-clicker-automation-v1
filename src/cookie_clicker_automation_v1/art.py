"""Find the game inside the Steam install, on Linux, Windows or Mac."""

import os
import re
import sys
from pathlib import Path

# The usual places, then Flatpak and Snap.
LINUX = ("~/.local/share/Steam", "~/.steam/steam", "~/.steam/root",
         "~/.var/app/com.valvesoftware.Steam/.local/share/Steam", "~/.var/app/com.valvesoftware.Steam/data/Steam",
         "~/snap/steam/common/.local/share/Steam")
MAC = ("~/Library/Application Support/Steam",)
# Where the game keeps src, save and mods inside its Steam folder: Windows and Proton first, then Mac.
# The Mac place comes from SteamDB's list of files (depot 1454402) and from how Electron and start.js look for them.
INSIDE = ("resources/app", "*.app/Contents/Resources/app")
# Steam's list of drives has "path" lines. Before 2021 it had numbered lines instead.
DRIVE = re.compile(r'^\s*"(?:path|\d+)"\s+"((?:[^"\\]|\\.)*[/\\](?:[^"\\]|\\.)*)"', re.MULTILINE | re.IGNORECASE)


def steam_folders():
    if sys.platform == "win32":
        import winreg

        folders = []
        for root, key, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(root, key) as opened:
                    folder = winreg.QueryValueEx(opened, name)[0]
            except OSError:
                continue
            if folder:
                folders.append(Path(folder))
        return [*folders, Path(os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)") / "Steam"]
    return [Path(folder).expanduser() for folder in (MAC if sys.platform == "darwin" else LINUX)]


def libraries(steam):
    """The Steam folder itself and any other drives it installs games to."""
    yield steam
    for listing in (steam / "steamapps/libraryfolders.vdf", steam / "config/libraryfolders.vdf"):
        try:
            text = listing.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for path in DRIVE.findall(text):
            yield Path(re.sub(r"\\(.)", r"\1", path))


def find_app(folders=None):
    """The game's app folder, which holds src, save and mods."""
    for steam in folders or steam_folders():
        for library in libraries(steam):
            game = library / "steamapps/common/Cookie Clicker"
            for pattern in INSIDE:
                try:
                    for app in sorted(game.glob(pattern)):
                        if (app / "src/img/goldCookie.png").exists():
                            return app
                except OSError:
                    continue  # a drive that is unplugged or off limits
    raise SystemExit("Can't find Cookie Clicker's files. Install it in Steam first, or pass its img folder with --art.")


def find_art():
    return find_app() / "src/img"


def find_save(art):
    """The game's save file, given its img folder."""
    return Path(art).parents[1] / "save/save.cki"
