"""The connection between the bot and its HUD: one JSON message per line.

Linux and Mac use a private socket file. On Windows it is a port on this computer only, with a
random key that is kept in the user's own folder. A HUD there sends the key as its first line.
"""

import contextlib
import json
import os
import secrets
import socket
import stat
import sys
import threading
import time
from pathlib import Path

from .folders import (
    NAME,
    CantWrite,
    explain,
    make_folder,
    runtime_folder,
    write_private,
)

HAS_FILES = sys.platform != "win32" and hasattr(socket, "AF_UNIX")
PATIENCE = 5  # seconds before giving up on a HUD that has stopped reading
LONGEST_MESSAGE = 100_000


def socket_path():
    folder = runtime_folder()
    if not HAS_FILES:
        return folder / f"{NAME}.address"
    # Socket files can't have long paths. A Mac allows 103 letters, which a home folder nearly fills.
    longest = 103 if sys.platform == "darwin" else 107
    for path in (folder / f"{NAME}.sock", folder / "bot.sock"):
        if len(os.fsencode(path)) <= longest:
            return path
    return shared_folder() / "bot.sock"


def shared_folder(base="/tmp"):
    """A private folder in the shared one. Somebody else could have made it first, so check."""
    folder = Path(base) / f"cookie-clicker-{os.getuid()}"
    make_folder(folder, 0o700)
    found = folder.lstat()
    if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid() or found.st_mode & 0o077:
        raise CantWrite(f"{folder} belongs to someone else or is open to others. Remove it, then try again.")
    return folder


def dial(path=None):
    """Connect to a running bot. Raises OSError if there is none."""
    path = path or socket_path()
    if HAS_FILES:
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(1)
        try:
            s.connect(str(path))
        except OSError:
            s.close()
            raise
        return s
    if not is_running(path):
        raise ConnectionRefusedError("no bot is running")
    try:
        port, key = path.read_text(encoding="utf-8").split()
        address = "127.0.0.1", int(port)
    except ValueError as problem:
        raise OSError("unreadable address") from problem
    s = socket.create_connection(address, timeout=1)
    try:
        s.sendall(key.encode() + b"\n")
        # The bot can still have been replaced just now. Only it answers with a status.
        if s.recv(1, socket.MSG_PEEK) != b"{":
            raise ConnectionRefusedError("that isn't the bot")
    except OSError:
        s.close()
        raise
    return s


def send(message, path=None):
    """Send one message to a running bot. Returns False if none is running."""
    try:
        with dial(path) as s:
            s.sendall(json.dumps(message).encode() + b"\n")
            s.shutdown(socket.SHUT_WR)
            # Closing with news still unread can throw the message away, so wait for the bot to hang up.
            end = time.monotonic() + 2
            while time.monotonic() < end and s.recv(65536):
                pass
        return True
    except OSError:
        return False


def is_running(path):
    """Whether a bot has the lock. A crash leaves its address behind, and by now any program can have that port."""
    try:
        with open(path.with_suffix(".lock"), "r+b") as file:
            lock(file)
            unlock(file)
    except SystemExit:
        return True
    except OSError:
        pass  # there has never been one
    return False


def lock(file):
    """Mark this file as held by the running bot. The system lets go of it even after a crash."""
    try:
        if sys.platform == "win32":
            import msvcrt

            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as problem:
        # Some network drives for Linux and Mac have no locks. There the check at the start has to do.
        if sys.platform == "win32" or isinstance(problem, BlockingIOError):
            raise SystemExit("It's already running. Use its panel, or stop it with the quit command.") from problem


def unlock(file):
    if sys.platform == "win32":
        import msvcrt

        with contextlib.suppress(OSError):
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)  # closing alone can take Windows a while
    file.close()


class Link:
    """Sends `status()` to every connected HUD a few times a second and passes commands to `handle`.

    `extra()` returns a number and a message for news that rarely changes. Each HUD gets the message once,
    and again whenever the number is a new one. Zero means there is nothing to send yet.
    """

    def __init__(self, status, handle, path=None, interval=0.2, extra=None):
        self.status, self.handle, self.interval, self.extra = status, handle, interval, extra
        self.path = path or socket_path()
        self.stopped = threading.Event()
        self.key = b""
        self.server = self.held = None  # held: the lock file, once it is ours

    def start(self):
        make_folder(self.path.parent, 0o700)
        try:
            file = open(self.path.with_suffix(".lock"), "a+b")  # noqa: SIM115 (held while running)
        except OSError as problem:
            raise explain(problem, self.path.parent) from problem
        try:
            for left in reversed(range(5)):  # a panel that looks for the bot holds the lock for a moment
                try:
                    lock(file)
                    break
                except SystemExit:
                    if not left:
                        raise
                    time.sleep(0.05)
            self.held = file
            self._open()
        except BaseException:
            self.stop()
            file.close()
            raise
        threading.Thread(target=self._accept, daemon=True).start()

    def _open(self):
        """Nobody else holds the lock, so a socket file that is still here was left by a crash."""
        self.path.unlink(missing_ok=True)
        if HAS_FILES:
            self.server = socket.socket(socket.AF_UNIX)
            self.server.bind(str(self.path))
            self.path.chmod(0o600)
            self.server.listen()
        else:
            self.server = socket.create_server(("127.0.0.1", 0))
            self.key = secrets.token_hex(24).encode()
            write_private(self.path, f"{self.server.getsockname()[1]} {self.key.decode()}")
        self.server.settimeout(0.5)  # so that it notices `stop` on every system

    def stop(self):
        self.stopped.set()
        if self.server:
            self.server.close()
        if self.held:
            with contextlib.suppress(OSError):
                self.path.unlink()
            unlock(self.held)
            self.held = None

    def _accept(self):
        while not self.stopped.is_set():
            try:
                client, _ = self.server.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            client.settimeout(PATIENCE)
            threading.Thread(target=self._serve, args=(client,), daemon=True).start()

    def _lines(self, client, gone):
        waiting = b""
        while not (self.stopped.is_set() or gone.is_set()):
            try:
                chunk = client.recv(4096)
            except TimeoutError:
                continue
            except OSError:
                return
            waiting += chunk
            if not chunk or len(waiting) > LONGEST_MESSAGE:
                return
            *lines, waiting = waiting.split(b"\n")
            yield from lines

    def _serve(self, client):
        gone = threading.Event()  # nothing more can be sent to this HUD
        with client:
            lines = self._lines(client, gone)
            if self.key:
                hurry = threading.Timer(PATIENCE, gone.set)  # whoever says nothing doesn't get to stay
                hurry.start()
                known = secrets.compare_digest(next(lines, b"").strip(), self.key)
                hurry.cancel()
                if not known or gone.is_set():
                    return
            threading.Thread(target=self._write, args=(client, gone), daemon=True).start()
            for line in lines:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if isinstance(message, dict):
                    self.handle(message)

    def _news(self):
        """What to send to one HUD, one message after another."""
        seen = 0
        while not self.stopped.is_set():
            if self.extra:
                number, message = self.extra()
                if number and number != seen:
                    seen = number
                    yield message
            yield self.status()
            self.stopped.wait(self.interval)

    def _write(self, client, gone):
        try:
            for message in self._news():
                client.sendall(json.dumps(message, default=str).encode() + b"\n")
        except OSError:
            pass  # it closed, or stopped reading
        finally:
            gone.set()
            with contextlib.suppress(OSError):
                client.shutdown(socket.SHUT_RDWR)  # wakes the reader, so the HUD can connect again
