import os
import tempfile
from pathlib import Path

from cookie_clicker_automation_v1.link import Link, dial, send
from cookie_clicker_automation_v1.settings import Settings


def test_changes_are_checked_and_saved(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings(path)
    accepted = settings.change({"rate": 900, "golden": False, "buying": "everything", "nonsense": 1, "wrath": "yes"})
    assert sorted(accepted) == ["golden", "rate"]
    again = Settings(path)
    assert (again.rate, again.golden, again.buying, again.wrath) == (45, False, "auto", False)


def test_one_run_overrides_are_not_saved(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings(path)
    settings.override("rate", 33)
    settings.change({"golden": False})
    assert settings.rate == 33
    assert Settings(path).rate == 10


def test_damaged_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{oops")
    assert Settings(path).rate == 10


def test_a_message_too_long_or_not_json_does_no_harm(tmp_path):
    got = []
    with tempfile.TemporaryDirectory(prefix="cc-", dir=None if os.name == "nt" else "/tmp") as short:  # Macs need short paths
        link = Link(dict, got.append, Path(short) / "s.sock", 0.02)
        link.start()
        try:
            for text in (b"oops\n", b"[1]\n", b"x" * 300_000):
                with dial(link.path) as s:
                    try:
                        s.sendall(text)
                    except OSError:
                        pass  # it hung up on the long one
            assert send({"do": "pause"}, link.path)
        finally:
            link.stop()
    assert got == [{"do": "pause"}]
