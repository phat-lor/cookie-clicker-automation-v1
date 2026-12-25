"""Where this program keeps its own files on each system."""

import contextlib
import errno
import os
import secrets
import sys
from pathlib import Path

NAME = "cookie-clicker-automation-v1"


class CantWrite(OSError):
    """A folder that can't be written to, explained in plain words."""


def config_folder():
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or "~/AppData/Roaming"
    elif sys.platform == "darwin":
        base = "~/Library/Application Support"
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(base).expanduser() / NAME


def runtime_folder():
    """For the connection between the bot and its HUD while it runs."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    return Path(base) if base and Path(base).is_dir() else config_folder()


def explain(problem, folder):
    """Turn an error from writing to a folder into one that says what to do. The path is long, so it comes last."""
    text = "Can't write to this folder. Check that it belongs to you and isn't read-only"
    if isinstance(problem, FileExistsError):
        text = "Can't make this folder, because a file is in the way"
    elif problem.errno == errno.ENOSPC:
        text = "The drive is full, so nothing can be written to this folder"
    elif sys.platform == "darwin" and problem.errno == errno.EPERM and ".app/" in f"{folder}/":
        text = ("Your Mac protects apps from changes. Allow your terminal app in System Settings, Privacy & Security, "
                "App Management, then try again. This folder is meant")
    return CantWrite(f"{text}: {folder}")


def make_folder(folder, mode=0o777):
    try:
        Path(folder).mkdir(mode=mode, parents=True, exist_ok=True)
    except OSError as problem:
        raise explain(problem, folder) from problem


def write_whole(path, text, mode=0o666):
    """Write a file so that it appears complete or not at all, even if the power goes."""
    path = Path(path)
    draft = path.with_name(f".{path.name}-{secrets.token_hex(4)}")
    try:
        with open(draft, "x", encoding="utf-8", newline="\n", opener=lambda name, how: os.open(name, how, mode)) as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(draft, path)
    except OSError as problem:
        with contextlib.suppress(OSError):
            draft.unlink()
        raise explain(problem, path.parent) from problem


def write_private(path, text):
    """The same, for something only this user may read. There is no moment when others could."""
    write_whole(path, text, 0o600)
