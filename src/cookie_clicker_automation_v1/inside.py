"""Play through the mod inside the game. Works when the game is minimized or out of sight."""

import hashlib
import hmac
import json
import secrets
import threading
import time

from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve

from .install import PORT, private_key
from .log import log
from .state import parse


class InsideGame:
    def __init__(self, on_news, port=PORT, key=None, on_leave=lambda: None):
        self.on_news = on_news  # called with each message from the game
        self.on_leave = on_leave  # called when the game closes or reloads
        self.number = 0  # goes up with every new connection
        self.port, self.listening = port, False
        self.refused = False
        self.key = key or private_key()
        self.connection = None
        self.latest = {}
        self.state = None
        self.state_number = 0  # goes up with every full look at the game
        self.heard_at = 0.0

    @property
    def connected(self):
        return self.connection is not None and bool(self.latest)

    def start(self):
        """Wait for the game on this computer only. Returns False while another program has the port."""
        if self.listening:
            return True
        try:
            # Game pages are local files. Websites have other origins and are turned away.
            self.server = serve(self._talk, "127.0.0.1", self.port, origins=["file://"], max_size=2**22)
        except OSError as problem:
            if not self.refused:
                log(f"Can't listen for the game: {problem}")
            self.refused = True
            return False
        self.listening = True
        threading.Thread(target=self._listen, args=(self.server,), daemon=True).start()
        return True

    def _listen(self, server):
        server.serve_forever()  # also ends when the computer runs out of files, so be ready to start again
        server.socket.close()
        self.listening = False

    def stop(self):
        if hasattr(self, "server"):
            self.server.shutdown()
            self.listening = False

    def _talk(self, connection):
        try:
            hello = json.loads(connection.recv(timeout=5))
            if hello.get("type") != "hello" or not self._knows_us(connection, str(hello.get("nonce"))):
                connection.close(1008, "wrong key")
                return
            if self.connection:  # a second game takes over, so the first one is let go properly
                self.connection.close()
                self._forget()
            self.connection = connection
            self.number += 1
            log(f"Connected to the game (version {hello.get('version')})")
            self.look(full=True)
            for line in connection:
                if self.connection is not connection:
                    break
                try:
                    self._hear(json.loads(line))
                except (KeyError, TypeError, ValueError, AttributeError) as problem:
                    log(f"Skipped news from the game that made no sense: {problem!r}")
        except (ConnectionClosed, TimeoutError, ValueError, AttributeError):
            pass
        finally:
            if self.connection is connection:
                self._forget()
                log("The game disconnected")

    def _knows_us(self, connection, nonce):
        """Both sides show that they know the key, without saying it: this one first, because the game says
        nothing to a program it doesn't know. Returns whether this is really our game."""
        mine = secrets.token_hex(16)
        connection.send(json.dumps({"do": "prove", "proof": self._proof("bot", nonce), "nonce": mine}))
        try:
            answer = json.loads(connection.recv(timeout=5))
            known = hmac.compare_digest(str(answer.get("proof")).encode(), self._proof("game", mine).encode())
        except (ConnectionClosed, TimeoutError):  # it didn't believe us, so its key is another one
            known = False
        if not known:
            self.on_news({"type": "stranger"})
        return known

    def _proof(self, who, nonce):
        return hmac.new(self.key.encode(), f"{who} {nonce}".encode(), hashlib.sha256).hexdigest()

    def _forget(self):
        self.connection, self.latest, self.state = None, {}, None
        self.on_leave()

    def _hear(self, message):
        self.heard_at = time.monotonic()
        if message.get("type") == "state":
            save = message.pop("save", None)
            if save:
                try:
                    self.state = parse(save)
                    self.state_number += 1
                except (ValueError, IndexError) as problem:
                    log(f"Couldn't read the game's state: {problem}")
            self.latest = message
        self.on_news(message)

    def order(self, **order):
        connection = self.connection
        if connection is None:
            return False
        try:
            connection.send(json.dumps(order))
            return True
        except (ConnectionClosed, OSError):
            return False

    def look(self, full=False):
        return self.order(do="state", save=full)

    def click(self):
        return self.order(do="click")

    def pop(self, kinds, late=0):
        """Catch these kinds; with `late`, golden cookies only in their last seconds."""
        return self.order(do="pop", kinds=kinds, late=late)

    def buy(self, kind, name, most):
        return self.order(do="buy", kind=kind, name=name, most=most)
