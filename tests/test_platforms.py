"""Pretend to be each system in turn: its Steam folders, its own folders and its kind of link.

Only the parts that differ between systems are faked. The files, sockets and locks are real.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from cookie_clicker_automation_v1 import art, folders, install, link

ON_WINDOWS = os.name == "nt"
real_permissions = pytest.mark.skipif(ON_WINDOWS or getattr(os, "geteuid", lambda: 1)() == 0,
                                      reason="needs ordinary Linux or Mac file permissions")
PLACES = {"win32": "resources/app", "linux": "resources/app", "darwin": "Cookie Clicker.app/Contents/Resources/app"}


def make_game(library, system="linux"):
    app = library / "steamapps/common/Cookie Clicker" / PLACES[system]
    (app / "src/img").mkdir(parents=True)
    (app / "src/img/goldCookie.png").touch()
    (app / "mods/local").mkdir(parents=True)
    return app


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for name in ("XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "APPDATA"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.fixture
def become(monkeypatch):
    def pretend(system):
        monkeypatch.setattr(sys, "platform", system)
    return pretend


@pytest.fixture
def registry(monkeypatch):
    """A stand-in for winreg. Fill it with {(root, key, name): value}."""
    values = {}

    class Key:
        def __init__(self, root, key):
            if not any(place[:2] == (root, key) for place in values):
                raise FileNotFoundError(key)
            self.place = root, key

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    def query(key, name):
        if (*key.place, name) not in values:
            raise FileNotFoundError(name)
        return values[*key.place, name], 1

    monkeypatch.setitem(sys.modules, "winreg", SimpleNamespace(
        HKEY_CURRENT_USER="user", HKEY_LOCAL_MACHINE="machine", OpenKey=Key, QueryValueEx=query))
    return values


@pytest.fixture
def short_folder():
    """Socket files need short paths, and pytest's own folders are too deep on a Mac."""
    with tempfile.TemporaryDirectory(prefix="cc-", dir=None if ON_WINDOWS else "/tmp", ignore_cleanup_errors=True) as name:
        yield Path(name)


# Finding the game


@pytest.mark.parametrize("place", [
    ".local/share/Steam", ".steam/steam", ".steam/root", ".var/app/com.valvesoftware.Steam/.local/share/Steam",
    ".var/app/com.valvesoftware.Steam/data/Steam", "snap/steam/common/.local/share/Steam"])
def test_linux_steam_folders(home, become, place):
    become("linux")
    app = make_game(home / place)
    assert art.find_app() == app and art.find_art() == app / "src/img"
    assert art.find_save(art.find_art()) == app / "save/save.cki"


def test_mac_app_bundle(home, become):
    become("darwin")
    app = make_game(home / "Library/Application Support/Steam", "darwin")
    assert art.find_app() == app


@pytest.mark.parametrize(("place", "name"), [
    (("user", r"Software\Valve\Steam"), "SteamPath"),
    (("machine", r"SOFTWARE\WOW6432Node\Valve\Steam"), "InstallPath")])
def test_windows_registry(home, become, registry, monkeypatch, place, name):
    become("win32")
    monkeypatch.setenv("ProgramFiles(x86)", str(home / "nothing"))
    registry[*place, name] = str(home / "My Steam")
    app = make_game(home / "My Steam")
    assert art.find_app() == app


def test_windows_without_registry_keys(home, become, registry, monkeypatch):
    become("win32")
    monkeypatch.setenv("ProgramFiles(x86)", str(home))
    app = make_game(home / "Steam")
    assert art.find_app() == app


def test_game_on_another_drive(home):
    steam, drive = home / "Steam", home / "Big drive é"
    app = make_game(drive)
    (steam / "steamapps").mkdir(parents=True)
    name = json.dumps(str(drive), ensure_ascii=False)  # Steam doubles backslashes the same way
    text = f"""
"libraryfolders"
{{
	"1"
	{{
		"path"		{name}
		"apps"
		{{
			"1454400"		"226758747"
		}}
	}}
}}
"""
    (steam / "steamapps/libraryfolders.vdf").write_text(text, encoding="utf-8")
    assert art.find_app([steam]) == app


@pytest.mark.parametrize("line", [r'"path"		"D:\\Games\\Steam Library"', r'	"1"		"D:\\Games\\Steam Library"'])
def test_windows_drive_names_are_unescaped(tmp_path, line):
    (tmp_path / "steamapps").mkdir()
    (tmp_path / "steamapps/libraryfolders.vdf").write_text('"libraryfolders"\n{\n' + line + '\n"1454400"  "226758747"\n}')
    assert [str(p) for p in art.libraries(tmp_path)] == [str(tmp_path), r"D:\Games\Steam Library"]


def test_a_missing_game_is_explained(home):
    with pytest.raises(SystemExit, match="Install it in Steam first"):
        art.find_app([home])


# This program's own folders


def test_own_folders(home, become, monkeypatch):
    become("darwin")
    assert folders.config_folder() == home / "Library/Application Support" / folders.NAME
    become("linux")
    assert folders.config_folder() == home / ".config" / folders.NAME
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(home / "missing"))
    assert folders.runtime_folder() == folders.config_folder()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(home))
    assert folders.runtime_folder() == home
    become("win32")
    monkeypatch.setenv("APPDATA", str(home / "Roaming"))
    assert folders.config_folder() == home / "Roaming" / folders.NAME


@pytest.mark.skipif(ON_WINDOWS, reason="Windows has no socket files")
@pytest.mark.parametrize("user", ["al", "a.rather.long.name", "x" * 60])
def test_socket_paths_fit_on_a_mac(become, monkeypatch, user):
    become("darwin")
    monkeypatch.setattr(link, "HAS_FILES", True)
    monkeypatch.setattr(link, "runtime_folder", lambda: Path(f"/Users/{user}/Library/Application Support") / folders.NAME)
    assert len(os.fsencode(link.socket_path())) <= 103


@real_permissions
def test_a_shared_folder_made_by_someone_else_is_refused(short_folder):
    trap = short_folder / f"cookie-clicker-{os.getuid()}"
    trap.mkdir()
    trap.chmod(0o777)
    with pytest.raises(OSError, match="open to others"):
        link.shared_folder(short_folder)


# Installing the mod


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "FOLDER", tmp_path / "config")
    return make_game(tmp_path / "Steam")


def test_install_and_uninstall(app):
    other = app / "mods/local/sampleMod"
    other.mkdir()
    target = install.install(app)
    code = (target / "main.js").read_text(encoding="utf-8")
    assert install.is_installed(app) and install.private_key() in code and "__KEY__" not in code
    install.install(app)  # again, over the old one
    assert sorted(p.name for p in target.iterdir()) == ["info.txt", "main.js"]
    assert install.uninstall(app) and not target.exists() and other.exists()
    assert not install.uninstall(app)


@real_permissions
def test_the_key_is_private_from_the_start(app, monkeypatch):
    modes, replace = {}, os.replace

    def watch(draft, path):
        modes[Path(path).name] = os.stat(draft).st_mode & 0o777
        replace(draft, path)

    monkeypatch.setattr(os, "replace", watch)
    old = os.umask(0o022)
    try:
        target = install.install(app)
    finally:
        os.umask(old)
    # The game stops at an info.txt it can't read, so anyone who shares the game must be able to.
    assert modes == {"game-key": 0o600, "main.js": 0o600, "info.txt": 0o644}
    assert (target / "main.js").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("damaged", [b"", b"short", b"'; bad code //" + b"x" * 40, b"\xff\xfe" * 30])
def test_a_damaged_key_is_replaced(app, damaged):
    install.FOLDER.mkdir()
    (install.FOLDER / "game-key").write_bytes(damaged)
    key = install.private_key()
    assert len(key) == 48 and install.private_key() == key


@pytest.fixture
def mod_files(tmp_path, monkeypatch):
    """A small made-up mod in place of ours, with some of the features missing."""
    folder = tmp_path / "mod"
    folder.mkdir()
    for name, text in {
        "insight.js": "function makeInsight() { return 2; }  // no line break at the end",
        "vault.js": "function makeVault(tell) { return 1; }\n",
        "main.js": "const PORT = __PORT__, KEY = '__KEY__';\nseen(PORT, KEY, makeVault(), makeInsight(), typeof makeBlatant);\n",
        "notes.js": "nothing to do with it",
        "info.txt": install.read("info.txt"),
    }.items():
        (folder / name).write_text(text, encoding="utf-8")
    monkeypatch.setattr(install, "FILES", folder)
    return folder


def test_the_features_are_joined_in_order(mod_files):
    text = install.joined_source(123, "abc")
    assert re.findall(r"^// ---- (.*)", text, re.MULTILINE) == ["vault.js", "insight.js", "main.js"]
    assert "const PORT = 123, KEY = 'abc';" in text and "__" not in text
    with pytest.raises(ValueError, match="quotes"):
        install.joined_source(123, "'; steal(); '")


def test_an_older_mod_is_noticed(app, mod_files, monkeypatch):
    assert not install.is_current(app)
    target = install.install(app, 1)
    assert install.is_current(app)
    (install.FOLDER / "game-key").unlink()
    install.install(app, 2)
    assert install.is_current(app)  # the port and the key don't count
    monkeypatch.setattr(install, "PORT", install.PORT + 1)
    assert not install.is_current(app)  # but the bot listening somewhere else does
    install.install(app)

    with (mod_files / "vault.js").open("a", encoding="utf-8") as file:
        file.write("// better now\n")
    assert not install.is_current(app) and install.is_installed(app)
    install.install(app)
    assert install.is_current(app)

    (mod_files / "info.txt").write_text(install.read("info.txt").replace("Lets", "Still lets"), encoding="utf-8")
    assert not install.is_current(app)
    install.install(app)
    (target / "info.txt").unlink()
    assert not install.is_current(app)  # the game wouldn't load it


def test_line_endings_dont_make_a_mod_old(app, mod_files):
    """Git gives Windows its own line endings."""
    install.install(app)
    for path in mod_files.iterdir():
        path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8", newline="\r\n")
    assert install.is_current(app)


def test_a_mod_from_before_versions_is_old(app):
    target = install.install(app)
    (target / "main.js").write_text("(function () {})();\n")
    assert install.is_installed(app) and not install.is_current(app)
    (target / "main.js").write_bytes(b"\xff\xfe")
    assert not install.is_current(app)


def test_a_failed_update_keeps_the_old_mod(app, mod_files, monkeypatch):
    target = install.install(app)
    before = {p.name: p.read_bytes() for p in target.iterdir()}
    (mod_files / "main.js").write_text("newer();")

    def full(*_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "fsync", full)
    with pytest.raises(folders.CantWrite, match="drive is full"):
        install.install(app)
    assert {p.name: p.read_bytes() for p in target.iterdir()} == before


def test_uninstall_after_a_power_cut(app):
    target = install.install(app)
    (target / ".main.js-0123abcd").write_text("half a dra")
    assert install.uninstall(app) and not target.exists()


def test_uninstall_leaves_a_folder_with_other_files(app):
    target = install.install(app)
    (target / "my notes.txt").touch()
    with pytest.raises(install.NotOurs, match="my notes.txt"):
        install.uninstall(app)
    assert (target / "main.js").exists()


def test_uninstall_leaves_another_mod(app):
    target = install.install(app)
    (target / "info.txt").write_text('{"ID": "sample mod"}')
    with pytest.raises(install.NotOurs, match="different mod"):
        install.uninstall(app)
    assert (target / "main.js").exists()


def make_link(place, target):
    try:
        place.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("this Windows account can't make links")


@pytest.mark.parametrize("which", ["mods", "mods/local", "mods/local/" + install.FOLDER_NAME])
def test_links_are_never_followed(app, tmp_path, which):
    install.install(app)
    away, place = tmp_path / "away", app / which
    place.rename(away)
    make_link(place, away)
    before = sorted(away.rglob("*"))
    for action in (install.install, install.uninstall):
        with pytest.raises(install.NotOurs, match="link"):
            action(app)
    assert sorted(away.rglob("*")) == before


def test_a_linked_file_is_not_ours(app, tmp_path):
    target = install.install(app)
    precious = tmp_path / "precious.js"
    precious.write_text("keep me")
    (target / "main.js").unlink()
    make_link(target / "main.js", precious)
    with pytest.raises(install.NotOurs):
        install.uninstall(app)
    install.install(app)  # replaces the link itself
    assert precious.read_text() == "keep me" and not (target / "main.js").is_symlink()


def test_install_needs_the_real_game_folder(tmp_path):
    with pytest.raises(install.NotOurs, match="isn't Cookie Clicker's folder"):
        install.install(tmp_path)
    assert not list(tmp_path.iterdir())


@real_permissions
def test_a_folder_that_cant_be_written_is_explained(app):
    (app / "mods/local").chmod(0o500)
    try:
        with pytest.raises(folders.CantWrite, match="read-only"):
            install.install(app)
    finally:
        (app / "mods/local").chmod(0o700)


def test_a_protected_mac_app_is_explained(become):
    become("darwin")
    place = "/x/Cookie Clicker.app/Contents"
    assert "App Management" in str(folders.explain(PermissionError(1, "Operation not permitted"), place))
    assert "read-only" in str(folders.explain(PermissionError(13, "Permission denied"), place))


# What is in the mod and in the finished package


needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
ONE_FUNCTION = """
const [file, name] = process.argv.slice(1), vm = require('node:vm');
const source = require('node:fs').readFileSync(file, 'utf8'), world = vm.createContext({});
vm.runInContext(source, world);
const rest = world[name] ? source.replace(String(world[name]), '') : source;
const comments = new RegExp('/[*][^]*?[*]/|//.*', 'g');
console.log(JSON.stringify([Object.getOwnPropertyNames(world), rest.replace(comments, '').trim()]));
"""


def syntax_errors(folder, text):
    """What Node says about a script. The ending keeps Node from reading it as a module."""
    path = folder / "script.cjs"
    path.write_text(text, encoding="utf-8")
    done = subprocess.run(["node", "--check", str(path)], check=False, capture_output=True, text=True, timeout=30)
    return done.stderr if done.returncode else ""


@needs_node
def test_the_joined_mod_has_no_syntax_errors(tmp_path):
    for name in (*install.PARTS, "main.js"):
        if (install.FILES / name).exists():
            assert not syntax_errors(tmp_path, install.read(name)), name
    assert not syntax_errors(tmp_path, install.joined_source(install.PORT, "0" * 48))


@needs_node
@pytest.mark.parametrize("broken", ["function makeVault(tell) {", "function makeVault() {} }", "const makeVault = ;",
                                    "function makeVault() {} /* never closed"])
def test_a_broken_part_is_noticed(tmp_path, mod_files, broken):
    assert not syntax_errors(tmp_path, install.joined_source(1, "x"))
    (mod_files / "vault.js").write_text(broken, encoding="utf-8")
    assert syntax_errors(tmp_path, install.joined_source(1, "x"))


@needs_node
@pytest.mark.parametrize("name", [name for name in install.PARTS if (install.FILES / name).exists()])
def test_a_feature_file_is_one_function(name):
    """Anything else at the top of a file could clash with the other files or run too early."""
    function = "make" + name.removesuffix(".js").capitalize()
    done = subprocess.run(["node", "-e", ONE_FUNCTION, str(install.FILES / name), function],
                          check=True, capture_output=True, text=True, timeout=30)
    assert json.loads(done.stdout) == [[function], ""]


def test_nothing_leaks_into_the_games_page(tmp_path):
    """In the real game code, away from the player's save. No bot listens, so the mod only waits."""
    from real_game import BROWSER, RealGame

    try:
        art.find_app()
    except SystemExit:
        pytest.skip("needs the installed game")
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    script = tmp_path / "main.js"
    script.write_text(install.joined_source(1, "x"), encoding="utf-8")
    game = RealGame(0, "x")
    try:
        names = "JSON.stringify(Object.getOwnPropertyNames(window))"
        before = set(json.loads(game.js(names)))
        game.js(f"Game.LoadMod({json.dumps(script.as_uri())})")
        name = json.dumps(json.loads(install.read("info.txt"))["ID"])  # has to match the name it registers
        end = time.monotonic() + 10
        while not game.js(f"!!Game.mods[{name}]"):
            assert time.monotonic() < end, "the mod didn't load"
            time.sleep(0.05)
        assert set(json.loads(game.js(names))) == before
    finally:
        game.close()


@pytest.mark.skipif(not shutil.which("uv"), reason="needs uv")
def test_the_package_has_every_file(tmp_path):
    """The mod and the HUD aren't Python, so they would be easy to leave out."""
    source = Path(install.__file__).parents[1]
    wanted = {p.relative_to(source).as_posix() for p in Path(install.__file__).parent.rglob("*")
              if p.is_file() and "__pycache__" not in p.parts}
    done = subprocess.run(["uv", "build", "--offline", "--wheel", "--out-dir", str(tmp_path), str(source.parent)],
                          check=False, capture_output=True, text=True, timeout=60)
    if "network was disabled" in done.stderr:
        pytest.skip("uv has to fetch its build tool first")
    assert done.returncode == 0, done.stderr
    with zipfile.ZipFile(next(tmp_path.glob("*.whl"))) as wheel:
        assert not wanted - set(wheel.namelist())


# The link. "port" is the Windows way, run for real on whatever system this is.


@pytest.fixture(params=["file", "port"])
def way(request, monkeypatch):
    if request.param == "file" and not link.HAS_FILES:
        pytest.skip("Windows has no socket files")
    monkeypatch.setattr(link, "HAS_FILES", request.param == "file")
    return request.param


@pytest.fixture
def run_link(short_folder):
    started = []

    def run(status=lambda: {"running": True}, handle=lambda _: None, extra=None):
        one = link.Link(status, handle, short_folder / "bot.sock", 0.02, extra)
        started.append(one)
        one.start()
        return one

    yield run
    for one in started:
        one.stop()


def test_link_both_ways(way, run_link):
    got = []
    bot = run_link(handle=got.append)
    with link.dial(bot.path) as s, s.makefile("r", encoding="utf-8") as lines:
        assert json.loads(lines.readline()) == {"running": True}
    for number in range(30):
        assert link.send({"n": number}, bot.path)
    assert got == [{"n": n} for n in range(30)]  # `send` waits until each one has arrived
    bot.stop()
    assert not bot.path.exists() and not link.send({}, bot.path)


def test_extra_news_goes_to_each_hud_once_and_after_a_change(way, run_link):
    offer, status = [0, {"catalogue": "none yet"}], {"state": "running"}
    bot = run_link(status=lambda: status, extra=lambda: tuple(offer))

    def news(lines, count):
        return [json.loads(lines.readline()) for _ in range(count)]

    def until(lines, wanted):
        """Read up to the line that is wanted. Everything before it has to be a status."""
        for _ in range(500):
            line = json.loads(lines.readline())
            if line == wanted:
                return
            assert line == status
        raise AssertionError(f"never got {wanted}")

    with link.dial(bot.path) as s, s.makefile("r", encoding="utf-8") as early:
        assert news(early, 5) == [status] * 5  # number 0: nothing to send yet
        first, second = {"catalogue": "first"}, {"catalogue": "second"}
        offer[:] = 1, first
        until(early, first)
        assert news(early, 5) == [status] * 5

        with link.dial(bot.path) as t, t.makefile("r", encoding="utf-8") as late:
            assert news(late, 6) == [first] + [status] * 5  # it wasn't there for the first one
            offer[:] = 2, second
            for lines in (early, late):
                until(lines, second)
                assert news(lines, 5) == [status] * 5


@pytest.mark.parametrize("key", ["0" * 48, "é" * 24, ""])
def test_a_wrong_key_gets_nothing(monkeypatch, run_link, key):
    monkeypatch.setattr(link, "HAS_FILES", False)
    got = []
    bot = run_link(handle=got.append)
    port = int(bot.path.read_text().split()[0])
    with socket.create_connection(("127.0.0.1", port), timeout=2) as s:
        s.sendall(key.encode() + b'\n{"do": "quit"}\n')
        try:
            assert s.recv(100) == b""
        except ConnectionError:
            pass
    bot.path.write_text(f"{port} {'0' * 48}")
    assert not link.send({"do": "quit"}, bot.path)
    assert not got


@real_permissions
def test_link_files_are_private(way, run_link):
    assert run_link().path.stat().st_mode & 0o777 == 0o600


def test_only_one_bot_at_a_time(way, run_link):
    first = run_link()
    with pytest.raises(SystemExit, match="already running"):
        run_link()
    assert link.send({}, first.path)  # and the first one is unharmed
    first.stop()
    run_link()


def test_two_bots_starting_at_the_same_moment(way, run_link):
    gate, results = threading.Barrier(8), []

    def start():
        gate.wait()
        try:
            run_link()
            results.append("ran")
        except SystemExit:
            results.append("gave up")

    threads = [threading.Thread(target=start) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert sorted(results) == ["gave up"] * 7 + ["ran"]


def test_starts_after_a_crash(way, run_link, short_folder):
    code = textwrap.dedent("""
        import os, sys, pathlib
        from cookie_clicker_automation_v1 import link
        link.HAS_FILES = sys.argv[2] == "file"
        link.Link(dict, print, pathlib.Path(sys.argv[1])).start()
        os._exit(9)
    """)
    path = short_folder / "bot.sock"
    assert subprocess.run([sys.executable, "-c", code, str(path), way], check=False, timeout=30).returncode == 9
    assert path.exists() and not link.send({}, path)
    assert link.send({}, run_link().path)


def test_another_program_on_an_old_port_is_not_the_bot(monkeypatch, short_folder):
    monkeypatch.setattr(link, "HAS_FILES", False)
    with socket.create_server(("127.0.0.1", 0)) as stranger:
        path = short_folder / "bot.sock"
        path.write_text(f"{stranger.getsockname()[1]} {'0' * 48}")
        assert not link.send({}, path)
        path.write_text("nonsense here")
        assert not link.send({}, path)


def test_a_hud_that_stops_reading_is_let_go(way, monkeypatch, run_link):
    monkeypatch.setattr(link, "PATIENCE", 0.3)
    bot = run_link(status=lambda: {"filler": "x" * 500_000})
    before = threading.active_count()
    with link.dial(bot.path):
        end = time.monotonic() + 10
        time.sleep(0.2)
        while threading.active_count() > before:
            assert time.monotonic() < end, "still writing to a HUD that doesn't read"
            time.sleep(0.05)
    assert link.send({}, bot.path)


def test_lock_on_windows(become, monkeypatch, tmp_path):
    """The Windows branch with a stand-in for msvcrt."""
    held = set()

    def locking(number, mode, size):
        place = os.fstat(number).st_ino
        if mode == "unlock":
            held.remove(place)
        elif place in held:
            raise OSError(0, "Wine gives no reason, and Windows says 'Permission denied'")
        else:
            held.add(place)

    monkeypatch.setitem(sys.modules, "msvcrt", SimpleNamespace(LK_NBLCK="lock", LK_UNLCK="unlock", locking=locking))
    become("win32")
    with open(tmp_path / "lock", "a+b") as one, open(tmp_path / "lock", "a+b") as two:
        link.lock(one)
        with pytest.raises(SystemExit, match="already running"):
            link.lock(two)
        link.unlock(one)
        link.lock(two)


# Starting without the Linux-only packages


IMPORTS = """
import asyncio, importlib, pathlib, pkgutil, shutil, subprocess, sys, tempfile
import websockets.sync.server  # the standard library must load as the system it really runs on

class Blocked:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("cv2", "numpy", "Xlib"):
            raise ModuleNotFoundError(name)

sys.meta_path.insert(0, Blocked())
sys.platform = sys.argv[1]
import cookie_clicker_automation_v1 as package
for module in pkgutil.iter_modules(package.__path__):
    # The first three are only for playing by looking at the screen, and the HUD's window needs PySide6.
    if module.name not in ("store", "vision", "window", "window_hud", "__main__"):
        importlib.import_module(f"{package.__name__}.{module.name}")
from cookie_clicker_automation_v1.bot import Bot
from cookie_clicker_automation_v1.settings import Settings

folder = pathlib.Path(sys.argv[2])
bot = Bot(Settings(folder / "settings.json"), folder / "app/src/img")
assert bot.screen is None
assert bot.status()["state"] == "no window" and bot.status()["help"]
bot.handle({"do": "pause"})
bot.handle({"do": "install"})
assert bot.installed and not bot.running
assert not {"cv2", "numpy", "Xlib"} & set(sys.modules)
"""


@pytest.mark.parametrize("system", ["win32", "darwin"])
def test_runs_without_the_linux_packages(tmp_path, system):
    (tmp_path / "app/src/img").mkdir(parents=True)
    env = os.environ | {"HOME": str(tmp_path), "USERPROFILE": str(tmp_path), "APPDATA": str(tmp_path)}
    env.pop("DISPLAY", None)
    done = subprocess.run([sys.executable, "-c", IMPORTS, system, str(tmp_path)],
                          check=False, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
