"""Put the connecting mod into the game's own folder for local mods, or take it out again."""

import hashlib
import json
import re
import secrets
from pathlib import Path

from .folders import explain, make_folder, write_private, write_whole
from .settings import FOLDER

PORT = 24765  # below the ones that systems hand out to other programs by themselves
FILES = Path(__file__).parent / "mod"
FOLDER_NAME = "cookieClickerAutomationV1"
# The features, in the order they are joined. A missing file is skipped. main.js comes last and uses them.
PARTS = ("vault.js", "blatant.js", "unlocks.js", "autopilot.js", "minigames.js", "insight.js")
# What `install` writes, and the drafts that a power cut in the middle of it could leave behind.
OURS = re.compile(r"info\.txt|main\.js|\.(info\.txt|main\.js)-[0-9a-f]{8}|\.DS_Store|desktop\.ini|Thumbs\.db")  # the system makes the last three


class NotOurs(OSError):
    """Something about the mod folder isn't as `install` left it, so it stays untouched."""


def private_key():
    """A random key shared by the bot and the mod, so nothing else can pose as the game."""
    path = FOLDER / "game-key"
    try:
        key = path.read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        key = ""
    if not re.fullmatch("[0-9a-f]{32,}", key):
        key = secrets.token_hex(24)
        make_folder(FOLDER, 0o700)
        write_private(path, key)
    return key


def mod_folder(app):
    return Path(app) / "mods/local" / FOLDER_NAME


# What goes in


def read(name):
    return (FILES / name).read_text(encoding="utf-8")


def unfilled():
    """The features and main.js inside one function, so that nothing leaks into the game's page."""
    names = [name for name in PARTS if (FILES / name).exists()] + ["main.js"]
    body = "\n".join(f"// ---- {name}\n{read(name).rstrip()}\n" for name in names)
    return f"(function () {{\n{body}}})();\n"


def first_line(script):
    """Names this version of the mod, whatever port and key it was installed with."""
    build = hashlib.sha256(f"{PORT} {script}".encode()).hexdigest()[:12]  # a new usual port is a new version
    return f"// Cookie Clicker Automation v1, build {build}"


def joined_source(port, key):
    """The whole mod as one script."""
    if not re.fullmatch(r"[\w-]*", key):
        raise ValueError("The key would break out of its quotes.")
    script = unfilled()
    return first_line(script) + "\n" + script.replace("__PORT__", str(int(port))).replace("__KEY__", key)


# Putting it there


def is_installed(app):
    return (mod_folder(app) / "main.js").exists()


def is_current(app):
    """Whether the installed mod is the one from this version of the program."""
    target = mod_folder(app)
    try:
        with (target / "main.js").open(encoding="utf-8") as file:
            build = file.readline().rstrip()
        return build == first_line(unfilled()) and (target / "info.txt").read_text(encoding="utf-8") == read("info.txt")
    except (OSError, ValueError):
        return False


def refuse_links(target):
    """A link could lead anywhere, so never write or delete through one."""
    for folder in (target.parents[1], target.parent, target):
        if folder.is_symlink() or folder.is_junction():
            raise NotOurs(f"{folder} is a link to another place, so it was left alone.")


def install(app, port=PORT):
    """Add the mod, or bring it up to date."""
    target = mod_folder(app)
    if not (Path(app) / "src").is_dir():
        raise NotOurs(f"{app} isn't Cookie Clicker's folder, so nothing was added.")
    refuse_links(target)
    script = joined_source(port, private_key())
    make_folder(target)
    write_private(target / "main.js", script)
    # The game ignores a folder without this file, so it goes in last. It stops at one it can't read,
    # so other people who share the game have to be able to.
    write_whole(target / "info.txt", read("info.txt"))
    return target


# Taking it out


def check_ours(target):
    """The files in the folder. Raises NotOurs unless they are only what `install` wrote."""
    refuse_links(target)
    if not target.is_dir():
        raise NotOurs(f"{target} isn't a folder, so it was left alone.")
    items = sorted(target.iterdir())
    strange = [item.name for item in items if not OURS.fullmatch(item.name) or item.is_symlink() or not item.is_file()]
    if strange:
        raise NotOurs(f"{target} also holds {', '.join(strange)}. Move that out first, then try again.")
    if target / "info.txt" in items:
        try:
            same = json.loads((target / "info.txt").read_text(encoding="utf-8"))["ID"] == json.loads(read("info.txt"))["ID"]
        except (ValueError, KeyError, TypeError):
            same = False
        if not same:
            raise NotOurs(f"{target} holds a different mod, so it was left alone.")
    return items


def uninstall(app):
    """Remove only our own mod folder. Returns whether there was one."""
    target = mod_folder(app)
    if not (target.exists() or target.is_symlink()):
        return False
    items = check_ours(target)
    try:
        for item in items:
            item.unlink(missing_ok=True)
        target.rmdir()  # only ever removes an empty folder
    except OSError as problem:
        raise explain(problem, target) from problem
    return True
