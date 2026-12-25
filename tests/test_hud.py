"""The HUD, driven like a player would, against a stand-in for the bot. Any QML warning fails the test."""

import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

import pytest

from cookie_clicker_automation_v1 import hud
from cookie_clicker_automation_v1.link import Link
from cookie_clicker_automation_v1.settings import Settings, Values

pytest.importorskip("PySide6.QtQuick")
UI = Path(hud.__file__).parent / "hud/ui"
NOISE = "This plugin does not support"  # the offscreen screen has fewer talents than a real one
# A second screen stands to the left of the main one, where places are negative.
SCREENS = {"screens": [
    {"name": name, "x": x, "y": 0, "width": 1200, "height": 900, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}
    for name, x in (("main", 0), ("second", -1200))]}


def item(id, group, label, type="toggle", default=False, **more):
    tier = "blatant" if id.startswith("blatant") else "autopilot"
    return {"id": id, "group": group, "label": label, "type": type, "default": default, "tier": tier,
            "help": f"{label}, explained in one short sentence.", **more}


def made_up_catalogue():
    """Bigger than the real one, with every kind of control and some awkward shapes."""
    items = []
    for tier, groups in (("auto", ("Ascending", "Garden", "Stock market", "Grimoire", "Pantheon", "Dragon", "Seasons")),
                         ("blatant", ("Speed", "Cookies", "Golden cookies", "Unlocks", "Peeking", "Buildings"))):
        for g, group in enumerate(groups):
            base = f"{tier}_{group.lower().replace(' ', '_')}"
            items += [
                item(f"{base}_on", group, f"Look after the {group.lower()}"),
                item(f"{base}_careful", group, "Be careful about it"),
                item(f"{base}_least", group, "At least", "range", 10, min=0, max=100, step=5, unit="%"),
                item(f"{base}_often", group, "Speed", "range", 1, min=1, max=10_000, step=1, unit="×"),
                item(f"{base}_few", group, "How bold", "choice", "calm",
                     options=[{"value": v, "label": v.title()} for v in ("calm", "bold")]),
                item(f"{base}_many", group, "Which one", "choice", "one", options=[
                    {"value": v, "label": v.title()} for v in ("one", "two", "three", "four", "five", "six", "business season")]),
                item(f"{base}_go", group, "Do it once", "action", None),
                item(f"{base}_big", group, "Do the big one", "action", None, confirm="Sell everything? This can't be undone."),
            ]
            if g == 2:
                items.append(item(f"{base}_long", group, "Buy low, sell high, repeat"))
    presets = [
        {"id": "gentle", "tier": "autopilot", "label": "Gentle", "help": "A light touch.",
         "values": {"auto_garden_on": True, "auto_garden_careful": True}},
        {"id": "asleep", "tier": "autopilot", "label": "While I sleep", "help": "Everything that can run by itself.",
         "values": {i["id"]: True for i in items if i["type"] == "toggle" and i["tier"] == "autopilot"}},
        {"id": "everything", "tier": "autopilot", "label": "Full autopilot", "help": "Plays by itself.",
         "confirm": "Let it play for you? It also ends your run.", "values": {"auto_ascending_on": True}},
        {"id": "chaos", "tier": "blatant", "label": "Chaos", "help": "All of it at once.",
         "values": {"blatant_speed_on": True, "blatant_speed_often": 500}},
    ]
    return {"items": items, "presets": presets}


INSIGHT = [
    {"id": "golden", "group": "Golden cookies", "label": "Next golden cookie", "value": "soon", "progress": 0.7, "until": 95,
     "tone": "wait", "help": "The earliest and latest it can come, from the game's own rules."},
    {"id": "lucky", "group": "Golden cookies", "label": "Bank for a full Lucky", "value": "74.1 million", "progress": 0.31,
     "until": None, "tone": None, "help": "A Lucky cookie pays at most 15% of your bank."},
    {"id": "combo", "group": "Golden cookies", "label": "Buffs right now", "value": "Frenzy and Dragonflight together, 7,777 times your income",
     "progress": None, "until": 13, "tone": "good", "help": "What is active now."},
    {"id": "legacy", "group": "Ascending", "label": "Prestige if you ascend", "value": "+12", "progress": 0.12, "until": None,
     "tone": "warn", "help": "Usually worth it from 365."},
    {"id": "garden", "group": "Garden", "label": "Next garden tick", "value": "3 ripe", "progress": 0.9, "until": 4000,
     "tone": "good", "help": "Plants grow once per tick."},
]


class FakeBot:
    """Serves the status from the contract and carries out what the HUD asks."""

    def __init__(self, folder, **changes):
        self.settings = Settings(folder / "settings.json")
        self.got = []
        self.offer(made_up_catalogue())
        self.news = {
            "state": "running", "running": True, "help": "Open Cookie Clicker in Steam.", "inside": True,
            "hidden": False, "installed": True, "outdated": False, "rate": 9.8, "bank": 1.234e6, "bank_text": "1.234 million",
            "cps_text": "12,451",
            "counts": {"big cookie": 18_204, "golden cookie": 12, "reindeer": 3, "fortune": 1, "bought": 41},
            "events": [{"id": i, "time": f"09:5{i}", "kind": "bought", "text": f"Bought Grandma {i}"} for i in range(1, 7)],
            "next": {"name": "Alchemy lab", "price_text": "2.4 million", "affordable": False, "progress": 0.51,
                     "detail": "In about 2 minutes. Pays for itself in 41 minutes.", "ask": False},
            "session": {"seconds": 8040, "earned_text": "61.2 million", "per_hour_text": "27.4 million",
                        "history": [2000 + 170 * i + (i * 7919 % 13) * 90 for i in range(60)]},
            "insight": INSIGHT,
            "suite": {"blatant": False, "sandbox": False, "steam_held": False,
                      "unavailable": {"auto_grimoire_on": "You need more mana first."}
                      | {i["id"]: "The garden opens with your first sugar lump on farms."
                         for i in self.catalogue["items"] if i["group"] == "Garden"},
                      "vault": [{"id": "2", "time_text": "09:41", "label": "Before blatant", "cookies_text": "1.2 million"},
                                {"id": "1", "time_text": "Yesterday", "label": "Kept by you", "cookies_text": "340,120"}]},
            "reminder": None, "area": None, "cookie": None, "on_screen": None,
        } | changes
        self.link = Link(self.status, self.handle, folder / "hud.sock", 0.05, lambda: (self.offers, {"catalogue": self.catalogue}))

    offers = 0

    def offer(self, catalogue):
        self.catalogue, self.offers = catalogue, self.offers + 1

    def status(self):
        return self.news | {"settings": self.settings.as_dict()}

    def note(self, text, kind="info", times=1):
        """The bot puts a burst of purchases in one event, which comes again with a new number."""
        events, last = self.news["events"], self.news["events"][-1]["id"] if self.news["events"] else 0
        events = events[:-1] if times > 1 else events
        self.news["events"] = [*events, {"id": last + 1, "time": "10:00", "kind": kind, "text": text, "times": times}][-6:]

    def suite(self, **changes):
        self.news["suite"] = self.news["suite"] | changes

    def handle(self, message):
        self.got.append(message)
        if isinstance(message.get("set"), dict):
            self.settings.change(message["set"])
            on = self.settings.blatant
            self.suite(blatant=on, sandbox=on and not self.settings.blatant_real, steam_held=on and self.settings.hold_steam)
        match message.get("do"):
            case "toggle" | "start" | "pause" as what:
                running = not self.news["running"] if what == "toggle" else what == "start"
                self.news |= {"running": running, "state": "running" if running else "paused"}
            case "dismiss":
                self.news["reminder"] = None
            case "install":
                self.news |= {"installed": True, "outdated": False, "help": "Restart Cookie Clicker once."}
            case "reset settings":
                self.settings.reset()
            case "act":
                self.note(f"Did {message['id']}")
            case "vault":
                self.note("Kept a copy" if message["what"] == "keep" else f"Went back to {message['id']}")


@pytest.fixture
def bot(tmp_path):
    bot = FakeBot(tmp_path)
    bot.link.start()
    yield bot
    bot.link.stop()


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    screens = tmp_path_factory.mktemp("screens") / "screens.json"
    screens.write_text(json.dumps(SCREENS))
    os.environ["QT_QPA_PLATFORM"] = f"offscreen:configfile={screens}"
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


class Shown:
    """The loaded window, with eyes and hands."""

    def __init__(self, app, path, keep=""):
        from cookie_clicker_automation_v1.window_hud import Host, Place, open_window

        self.app, self.warnings = app, []
        self.host, self.place = Host(path), Place()
        self.engine, self.window = open_window(self.host, self.place, keep=keep)
        assert self.window, self.warnings

    def wait(self, done, seconds=5):
        end = time.monotonic() + seconds
        while not done() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.004)
        assert done()

    def rest(self, seconds=0.28):
        """Long enough for a page to slide in or a group to open."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.004)

    def turn_to(self, page):
        from PySide6.QtCore import Q_ARG, QMetaObject

        QMetaObject.invokeMethod(self.window, "turnTo", Q_ARG("QVariant", page))
        self.rest()

    def items(self, item=None):
        item = item or self.window.contentItem()
        yield item
        for child in item.childItems():
            if child.isVisible():
                yield from self.items(child)

    def letters(self):
        return [item for item in self.items() if item.inherits("QQuickText") and item.width() > 0 and item.property("text")]

    def says(self, text):
        return any(text in item.property("text") for item in self.letters())

    def find(self, text, number=0):
        found = [item for item in self.letters() if item.property("text") == text]
        assert found and len(found) > number, (text, [item.property("text") for item in self.letters()])
        return found[number]

    def spot(self, item):
        from PySide6.QtCore import QPointF

        return item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()

    def press(self, text, number=-1):
        """Press the thing with this name, scrolling to it first if need be. By default the one on top."""
        self.rest(0.08)  # what just appeared may still be finding its place
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtTest import QTest

        found = self.find(text, number if number >= 0 else len([i for i in self.letters() if i.property("text") == text]) - 1)
        page = next((above for above in self.above(found) if self.scrolls(above)), None)
        turn, last = 240, -9
        while page and abs(page.property("contentY") - last) > 0.5:
            y, last = found.mapToItem(page, QPointF(0, 0)).y(), page.property("contentY")
            if 25 < y < page.height() - 45:
                break
            if (y < 25) != (turn > 0):
                turn = -turn * 0.6  # it went past, so go back in smaller steps
            QTest.wheelEvent(self.window, QPointF(160, 300), QPoint(0, round(turn)))
            self.rest(0.12)
        QTest.mouseClick(self.window, Qt.LeftButton, pos=self.spot(found))
        self.rest()

    @staticmethod
    def scrolls(item):
        return item.metaObject().className() == "QQuickFlickable" and item.property("interactive")

    @staticmethod
    def above(item):
        while item := item.parentItem():
            yield item

    def key(self, key, times=1, held=None):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        for _ in range(times):
            QTest.keyClick(self.window, key, held or Qt.NoModifier)
            self.rest(0.02)

    def write(self, text):
        for letter in text:
            self.key(letter)
        self.rest(0.3)


@pytest.fixture
def shown(app, bot):
    from PySide6.QtCore import qInstallMessageHandler

    warnings = []
    qInstallMessageHandler(lambda kind, where, text: NOISE in text or warnings.append(text))
    shown = Shown(app, bot.link.path)
    shown.host.start()
    shown.wait(lambda: shown.window.isVisible() and shown.window.height() > 300)
    shown.window.requestActivate()
    shown.wait(shown.window.isActive)
    yield shown
    shown.window.close()
    app.processEvents()
    qInstallMessageHandler(None)
    assert warnings == []


def test_every_page_loads_cleanly_in_every_theme_and_state(shown, bot):
    gone = {"state": "no window", "inside": False, "installed": False, "next": None, "bank": None, "session": None,
            "events": [], "insight": [], "suite": None, "reminder": None}
    for page in ("main", "suite", "insight", "session", "settings"):
        shown.turn_to(page)
        for theme in ("smoke", "clear", "frost", "honey", "desktop"):
            bot.settings.change({"hud_theme": theme})
            shown.rest(0.1)
        before = dict(bot.news)
        for state in ({"state": "paused", "running": False}, {"state": "yielding"}, {"state": "ascending"}, {"hidden": True}, gone):
            bot.news |= state
            shown.rest(0.08)
        bot.news = before


def test_nothing_moves_when_pages_change(shown, bot):
    tall, foot = shown.window.height(), shown.spot(shown.find("Stop"))
    assert shown.window.width() == 326 and tall < 580
    for page in ("suite", "insight", "session", "settings", "main"):
        shown.turn_to(page)
        assert (shown.window.height(), shown.spot(shown.find("Stop"))) == (tall, foot)
    bot.settings.change({"hud_compact": True})
    shown.wait(lambda: shown.window.height() == 54)


def test_opens_at_its_full_size(app, bot):
    bot.news["reminder"] = {"id": "w", "text": "Welcome! Turn the cookie to set the pace, and press it to pause. The other pages hold the rest."}
    shown, sizes = Shown(app, bot.link.path), []
    shown.window.visibleChanged.connect(lambda seen: sizes.append(shown.window.height()))
    shown.host.start()
    shown.wait(shown.window.isVisible)
    shown.rest()
    assert sizes == [shown.window.height()] and sizes[0] > 550
    shown.window.close()


def test_a_long_reminder_makes_every_page_taller_alike(shown, bot):
    bot.news["reminder"] = {"id": "long", "text": "Turn the cookie to set the pace, and press it to pause. The other pages hold the rest, "
                            "and this is a rather long way to say so, because long ones exist too."}
    shown.wait(lambda: shown.says("rather long way") and shown.window.height() > 550)
    tall = shown.window.height()
    for page in ("suite", "session", "main"):
        shown.turn_to(page)
        assert shown.window.height() == tall
        assert shown.spot(shown.find("Stop")).y() < tall - 10


def test_the_folder_lists_every_part_of_the_hud():
    listed = {line.split()[-1] for line in (UI / "qmldir").read_text().splitlines() if not line.startswith("#")}
    assert listed == {path.name for path in UI.glob("*.qml")}


# The suite


def test_new_features_appear_by_themselves(shown, bot):
    shown.turn_to("suite")
    assert not shown.says("Never seen before")
    bot.offer({**bot.catalogue, "items": [*bot.catalogue["items"], item("auto_new", "Brand new", "Never seen before")]})
    shown.wait(lambda: shown.says("Brand new"))
    shown.press("Brand new")
    shown.press("Never seen before")
    assert bot.got == [{"set": {"extras": {"auto_new": True}}}]
    shown.wait(lambda: shown.says("1 on"))


def test_every_kind_of_control_sends_its_value(shown, bot):
    from PySide6.QtCore import Qt

    shown.turn_to("suite")
    shown.press("Look after the ascending")
    shown.press("1×")
    shown.write("350")
    shown.key(Qt.Key_Return)
    shown.press("Bold")
    shown.press("One")
    shown.press("Business Season")
    shown.press("Do it once")
    assert [next(iter(m["set"]["extras"].items())) for m in bot.got[:-1]] == [
        ("auto_ascending_on", True), ("auto_ascending_often", 350), ("auto_ascending_few", "bold"),
        ("auto_ascending_many", "business season")]
    assert bot.got[-1] == {"do": "act", "id": "auto_ascending_go"}
    shown.wait(lambda: shown.says("Did auto_ascending_go"))  # the answer shows right there


def test_what_is_hard_to_undo_asks_first(shown, bot):
    from PySide6.QtCore import Qt

    shown.turn_to("suite")
    shown.press("Do the big one")
    assert shown.says("Sell everything?")
    shown.key(Qt.Key_Escape)
    shown.rest()
    assert not shown.says("Sell everything?") and bot.got == []
    shown.press("Do the big one")
    shown.press("Do the big one")  # now the button of the question
    assert bot.got == [{"do": "act", "id": "auto_ascending_big"}]


def test_unavailable_features_say_why_and_do_nothing(shown, bot):
    shown.turn_to("suite")
    assert shown.says("Not yet") and not shown.says("The garden opens with")
    for group, name in (("Grimoire", "Look after the grimoire"), ("Garden", "Look after the garden")):
        shown.press(group)
        shown.press(name)
    assert shown.says("The garden opens with")  # one reason for the whole group
    assert shown.says("You need more mana first.") and bot.got == []


def test_search_looks_through_both_tiers_and_lists_autopilot_first(shown, bot):
    from PySide6.QtCore import Qt

    bot.offer({**bot.catalogue, "items": sorted(bot.catalogue["items"], key=lambda one: one["tier"] != "blatant")})
    shown.key(Qt.Key_Slash)
    shown.rest()
    shown.write("once")
    shown.wait(lambda: shown.says("Ascending") and shown.says("Speed"))
    tiers = [item.property("text") for item in shown.letters() if item.property("text") in ("Autopilot", "Blatant")]
    assert tiers == sorted(tiers) and len(set(tiers)) == 2
    shown.write("xyz")
    shown.wait(lambda: shown.says("Nothing is called"))
    shown.key(Qt.Key_Escape)
    shown.wait(lambda: shown.says("Autopilot") and shown.says("Gentle"))


@pytest.mark.parametrize("word", ["undo", "backup", "restore"])
def test_search_finds_the_restore_points(shown, word):
    from PySide6.QtCore import Qt

    shown.key(Qt.Key_Slash)
    shown.rest()
    shown.write(word)
    assert shown.says("Restore points") and not shown.says("Nothing is called")


def test_a_preset_sets_all_its_values_and_all_off_undoes_it(shown, bot):
    shown.turn_to("suite")
    assert shown.spot(shown.find("Restore points")).y() < shown.spot(shown.find("Gentle")).y()
    shown.press("All off")
    assert bot.got == []  # nothing is on yet
    shown.press("Gentle")
    assert bot.got == [{"set": {"extras": {"auto_garden_on": True, "auto_garden_careful": True}}}]
    shown.wait(lambda: bot.settings.extras["auto_garden_on"])
    shown.press("All off")
    shown.wait(lambda: len(bot.got) == 2)
    every = {one["id"]: one["default"] for one in bot.catalogue["items"] if one["tier"] == "autopilot" and one["type"] != "action"}
    assert bot.got[-1] == {"set": {"extras": every}}


def test_a_preset_that_asks_first_carries_its_own_name(shown, bot):
    shown.turn_to("suite")
    shown.press("Full autopilot")
    assert shown.says("Let it play for you?")
    shown.press("Cancel")
    assert bot.got == []
    shown.press("Full autopilot")
    shown.press("Full autopilot")  # now the button of the question
    assert bot.got == [{"set": {"extras": {"auto_ascending_on": True}}}]
    shown.wait(lambda: bot.settings.extras.get("auto_ascending_on"))
    shown.press("Full autopilot")
    assert not shown.says("Let it play for you?")  # it is on already


def test_only_what_a_press_brought_about_answers_it(shown, bot):
    shown.turn_to("suite")
    shown.press("Do it once")
    shown.wait(lambda: shown.says("Did auto_ascending_go"))
    shown.press("Do it once")
    for kind, text in (("bought", "Bought Grandma for 5"), ("golden cookie", "Caught a golden cookie"), ("reindeer", "Caught a reindeer")):
        bot.note(text, kind)
        shown.rest()
        assert not shown.says(text)


def test_blatant_shows_on_every_page_and_has_a_way_back(shown, bot):
    shown.turn_to("suite")
    shown.press("Blatant")
    shown.press("Do it once")
    assert bot.got == []  # nothing works before the master switch
    shown.press("Blatant mode")
    assert bot.got == [{"set": {"blatant": True}}]
    for page in ("main", "insight", "session", "settings"):
        shown.turn_to(page)
        assert shown.says("Blatant, on a copy of your game")
        assert shown.says("Blatant mode isn't counted here.") == (page == "session")
    bot.settings.change({"hud_compact": True})
    shown.wait(lambda: shown.says("Blatant, on a copy"))
    bot.settings.change({"hud_compact": False})
    shown.rest()
    shown.press("Back to my real game")
    assert bot.got[-1] == {"set": {"blatant": False}}
    shown.wait(lambda: not shown.says("Blatant, on"))


def test_playing_for_real_asks_first(shown, bot):
    shown.turn_to("suite")
    shown.press("Blatant")
    shown.press("Play for real")  # changes nothing yet, so it doesn't ask
    shown.wait(lambda: bot.settings.blatant_real)
    shown.press("Blatant mode")
    assert shown.says("Cheat in your real game?")
    shown.press("Cancel")
    assert bot.got == [{"set": {"blatant_real": True}}]
    shown.press("Blatant mode")
    shown.press("Play for real")
    assert bot.got[1:] == [{"set": {"blatant": True}}]
    shown.wait(lambda: shown.says("Blatant, on your real game") and shown.says("Switch off"))


def test_going_from_the_copy_to_the_real_game_asks_first(shown, bot):
    bot.handle({"set": {"blatant": True}})
    bot.got.clear()
    shown.turn_to("suite")
    shown.press("Blatant")
    shown.press("Play for real")
    assert shown.says("What you did on the copy is dropped.") and bot.got == []
    shown.press("Play for real")
    assert bot.got == [{"set": {"blatant_real": True}}]


def test_restore_points(shown, bot):
    shown.turn_to("suite")
    shown.press("Restore points")
    shown.press("Store a restore point")
    shown.press("Go back", 0)
    assert shown.says("Go back to “Before blatant”?") and shown.says("is stored first")
    shown.press("Go back")
    assert bot.got == [{"do": "vault", "what": "keep"}, {"do": "vault", "what": "restore", "id": "2"}]


# The other pages


def test_insight_counts_down_between_news(shown):
    shown.turn_to("insight")
    assert shown.says("Next golden cookie") and shown.says("7,777 times your income")
    before = next(item for item in shown.letters() if item.property("text").startswith("1:3"))
    first = before.property("text")
    shown.wait(lambda: before.property("text") != first, 3)


def cards(**groups):
    """Made-up insight cards: how many each group has."""
    return [{"id": f"{group}_{i}", "group": group.title(), "label": f"{group.title()} {i}", "value": "not yet", "progress": None,
             "until": None, "tone": "good" if i == 0 else None, "help": f"About {group} {i}."}
            for group, number in groups.items() for i in range(number)]


def test_a_big_game_starts_with_the_first_groups_open(shown, bot):
    bot.news["insight"] = cards(now=2, goals=8, plants=5, market=6)
    shown.turn_to("insight")
    shown.wait(lambda: shown.says("Market"))
    assert shown.says("Goals 7") and not shown.says("Plants 1")
    shown.press("Plants")
    shown.press("Now")
    assert shown.says("Plants 1") and not shown.says("Now 1")


def test_a_group_that_moves_up_does_not_move_what_is_being_read(shown, bot):
    bot.news["insight"] = cards(now=3, goals=9, plants=8, market=9)
    shown.turn_to("insight")
    shown.wait(lambda: shown.says("Market"))
    shown.press("Plants")
    shown.press("Goals 6")  # scrolls there, and pins it
    line = shown.find("Goals 6")
    before = shown.spot(line)
    bot.news["insight"] = cards(market=9, now=5, goals=9, plants=8)
    shown.wait(lambda: shown.find("Market").mapToItem(line, 0, 0).y() > 0)
    shown.rest()
    assert abs(shown.spot(line).y() - before.y()) <= 1


def test_pinned_cards_stand_on_the_main_page(shown, bot):
    bot.news["insight"] = cards(goals=6)
    shown.turn_to("insight")
    tall = shown.window.height()
    for i in range(4):  # one more than there is room for
        shown.press(f"Goals {i}")
    shown.turn_to("main")
    assert [shown.says(f"Goals {i}") for i in range(4)] == [True, True, True, False]
    assert shown.window.height() == tall and not shown.says("Bought Grandma")
    bot.news["insight"] = cards(goals=1)  # what is gone for now gives its line back
    shown.wait(lambda: not shown.says("Goals 1") and shown.says("Bought Grandma"))
    shown.press("Goals 0")  # leads to its page
    assert shown.find("Goals")


def test_folds_and_pins_are_there_again_next_time(app, bot, tmp_path):
    keep = (tmp_path / "hud.ini").as_uri()
    bot.news["insight"] = cards(goals=3, plants=3)
    for first in (True, False):
        shown = Shown(app, bot.link.path, keep)
        shown.host.start()
        shown.wait(lambda: shown.window.isVisible() and shown.window.height() > 300)  # noqa: B023
        shown.turn_to("insight")
        if first:
            shown.press("Goals 1")
            shown.press("Plants")
            shown.rest(0.8)  # the file is written a moment later
        assert not shown.says("Plants 1")
        shown.turn_to("main")
        assert shown.says("Goals 1")
        shown.window.close()


def test_set_up_and_update(shown, bot):
    bot.news |= {"outdated": True}
    shown.wait(lambda: shown.says("Update the in-game part"))
    shown.press("Update")
    shown.wait(lambda: not shown.says("Update the in-game part"))
    bot.news |= {"state": "no window", "inside": False, "installed": False, "next": None}
    shown.wait(lambda: shown.says("Not connected"))
    shown.press("Set up")
    assert bot.got == [{"do": "install"}] * 2
    shown.wait(lambda: shown.says("Restart Cookie Clicker once."))


def test_presets_only_change_the_pace_while_buying_is_off(shown, bot):
    bot.settings.change({"buying": "off"})
    shown.rest()
    for name, rate in (("Fast", 40), ("Cozy", 5), ("Balanced", 10)):
        shown.press(name)
        assert bot.got[-1] == {"set": {"rate": rate}}
    bot.settings.change({"buying": "auto"})
    shown.rest()
    shown.press("Cozy")
    assert bot.got[-1] == {"set": {"rate": 5, "buying": "ask"}}


@pytest.mark.parametrize(("state", "name", "why"), [
    ("veil", "Veil is up", "It won't click while your Shimmering veil is on."),
    ("neverclick", "Holding back", "A few clicks would cost you Neverclick in this run."),
])
def test_says_why_it_does_not_click(shown, bot, state, name, why):
    bot.news["state"] = state
    shown.wait(lambda: shown.says(name) and shown.says(why))
    bot.settings.change({"hud_compact": True})
    shown.wait(lambda: shown.window.height() == 54)
    assert shown.says(name)


def test_screen_readers_get_the_headline_and_the_bank(shown):
    from PySide6.QtGui import QAccessible

    QAccessible.setActive(True)
    names = {QAccessible.queryAccessibleInterface(item).text(QAccessible.Name) for item in shown.letters()
             if QAccessible.queryAccessibleInterface(item)}
    assert {"Baking", "10 clicks a second", "1.234 million cookies in the bank"} <= names


def test_nothing_moves_by_itself_without_glow_and_flash(shown, bot):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    bot.settings.change({"hud_flash": False})
    shown.rest()
    tab = shown.find("Settings")
    QTest.mouseClick(shown.window, Qt.LeftButton, pos=shown.spot(tab) + QPoint(0, 1))
    shown.app.processEvents()
    first = shown.spot(shown.find("Clicking"))
    shown.rest()
    assert shown.spot(shown.find("Clicking")) == first
    assert shown.spot(shown.find("Give me the first go")).y() < shown.spot(shown.find("Buying")).y()


def test_reminders_and_asking_to_buy(shown, bot):
    bot.news |= {"reminder": {"id": "ascend", "text": "Ascending now would give 12 prestige levels."}}
    bot.news["next"] = bot.news["next"] | {"ask": True, "affordable": True}
    shown.wait(lambda: shown.says("12 prestige levels") and shown.says("Buy"))
    shown.press("Dismiss")
    shown.press("Skip")
    assert bot.got == [{"do": "dismiss", "id": "ascend"}, {"do": "skip", "name": "Alchemy lab"}]


def test_alerts_reach_the_player_outside_the_panel(shown, bot):
    calls = []
    shown.host.alerted.connect(calls.append)
    bot.note("Big combo running", "alert")
    shown.wait(lambda: calls == ["Big combo running"])
    bot.note("Bought a cursor", "bought")
    shown.rest()
    assert len(calls) == 1


def test_an_alert_stays_until_it_can_be_read(shown, bot):
    """Above the tabs, on every page, and no purchase takes its place."""
    from PySide6.QtCore import QPointF

    foot, text = shown.spot(shown.find("Stop")), "Ascending in 2 minutes: the gain you asked for. Press Stop to stay"
    bot.note(text, "alert")
    shown.wait(lambda: shown.says(text))
    for i in range(8):
        bot.note(f"Bought Grandma {i}", "bought")
        shown.rest(0.06)
    for page in ("suite", "insight", "session", "settings", "main"):
        shown.turn_to(page)
        line = shown.find(text, -1)  # on the session page it is in the log as well
        assert not line.property("truncated") and shown.spot(shown.find("Stop")) == foot
        assert line.mapToScene(QPointF(0, line.height())).y() < foot.y() - 15
    bot.note("A golden cookie is waiting", "alert")
    shown.wait(lambda: shown.says("A golden cookie is waiting"))
    shown.press("Stop")  # then nothing is about to happen any more
    shown.wait(lambda: not shown.says(text))


def test_how_long_alerts_stay(shown):
    from PySide6.QtQml import QQmlEngine, QQmlExpression

    stage = QQmlExpression(QQmlEngine.contextForObject(shown.window), shown.window,
                           """(() => { const stay = {};
                              for (const text of ["Ascending in 2 minutes: now", "Ends in 45 seconds", "A golden cookie is waiting"]) {
                                  Stage.raise(text); stay[text] = Math.round((Stage.alerts[Stage.alerts.length - 1].until - Date.now()) / 1000); }
                              Stage.putAway(); stay.left = Stage.alert; return JSON.stringify(stay); })()""")
    said = json.loads(stage.evaluate()[0])
    assert list(said.values()) == [120, 45, 20, "Ends in 45 seconds"]


def test_a_burst_of_purchases_shares_one_line(shown, bot):
    bot.note("Bought Mine for 5", "bought")
    shown.turn_to("session")
    shown.wait(lambda: shown.says("Bought Mine"))
    for times in (2, 3, 4):
        bot.note(f"Bought {times} things, last Mine for {times}", "bought", times)
        shown.rest(0.12)
    lines = [item.property("text") for item in shown.letters() if "Mine" in item.property("text")]
    assert lines == ["Bought 4 things, last Mine for 4"]
    bot.note("Caught a reindeer", "reindeer")
    shown.wait(lambda: shown.says("Caught a reindeer"))
    assert shown.says("Bought 4 things")


def test_only_a_new_line_in_the_log_glides_in(shown, bot):
    """A burst of purchases counts up in one line many times a second, and has to keep still."""
    def places(text, kind, times=1):
        bot.note(text, kind, times)
        shown.wait(lambda: shown.says(text))
        first = shown.spot(shown.find(text)).y()
        shown.rest()
        return first, shown.spot(shown.find(text)).y()

    first, then = places("Caught a reindeer", "reindeer")
    assert first < then
    first, then = places("Bought Farm for 1,100", "bought")
    assert first < then
    first, then = places("Bought 2 things, last Farm for 1,265", "bought", 2)
    assert first == then


def test_a_page_hands_over_to_the_next(shown, bot):
    from PySide6.QtCore import Q_ARG, QMetaObject

    shown.turn_to("settings")
    QMetaObject.invokeMethod(shown.window, "turnTo", Q_ARG("QVariant", "main"))
    shown.app.processEvents()
    assert shown.says("Cozy") and shown.says("Give me the first go")  # one fades out while the other comes in
    shown.press("Cozy")  # and only the new one takes presses
    shown.wait(lambda: bot.settings.rate == 5)
    shown.rest()
    assert not shown.says("Give me the first go")


def test_the_log_can_be_limited_to_one_kind(shown, bot):
    for kind, text in (("reindeer", "Reindeer clicked"), ("garden", "Petted the dragon"), ("blatant", "Made a million")):
        bot.note(text, kind)
    shown.turn_to("session")
    shown.wait(lambda: shown.says("Made a million"))
    for kind, there, away in (("Caught", "Reindeer clicked", "Petted the dragon"), ("Autopilot", "Petted the dragon", "Made a million")):
        if not shown.says("Alerts"):
            shown.press("Everything")
        shown.press(kind)
        assert shown.says(there) and not shown.says(away)


def test_one_button_stops_everything(shown, bot):
    bot.handle({"set": {"blatant": True}})
    shown.wait(lambda: shown.says("Blatant, on a copy"))
    bot.got.clear()
    shown.turn_to("insight")  # it is there on every page
    shown.press("Stop")
    assert bot.got == [{"set": {"blatant": False}}, {"do": "pause"}]
    shown.wait(lambda: shown.says("Start"))
    shown.press("Start")
    assert bot.got[-1] == {"do": "start"}


def test_pages_keep_their_place(shown, bot):
    from PySide6.QtCore import Qt

    def at():
        return next(item.property("contentY") for item in shown.items() if shown.scrolls(item))

    shown.turn_to("suite")
    shown.key(Qt.Key_End)
    shown.rest()
    down = at()
    assert down > 40
    bot.settings.change({"extras": {"auto_ascending_on": True}})
    bot.note("Something else")
    shown.press("Blatant")
    shown.turn_to("main")
    shown.turn_to("suite")
    shown.press("Autopilot")
    assert at() == pytest.approx(down, abs=1)


def test_stays_out_of_sight_with_the_game(shown, bot):
    bot.settings.change({"hud_hide": True})
    bot.news["hidden"] = True
    shown.wait(lambda: not shown.window.isVisible())
    bot.news["hidden"] = False
    shown.wait(shown.window.isVisible)


# The keyboard


def test_the_keyboard_reaches_everything_and_shows_where_it_is(shown, bot):
    from PySide6.QtCore import Qt

    shown.key(Qt.Key_Tab)
    shown.key(Qt.Key_Space)
    shown.key(Qt.Key_Right)
    shown.wait(lambda: bot.got == [{"do": "toggle"}, {"set": {"rate": 11}}])
    for page, least in (("main", 12), ("suite", 16), ("insight", 10), ("session", 3), ("settings", 14)):
        shown.turn_to(page)
        seen = []
        while True:
            shown.key(Qt.Key_Tab)
            on = shown.window.activeFocusItem()
            if on in seen:
                break
            seen.append(on)
            assert on.isVisible(), on.metaObject().className()
            outline = [i for i in shown.items(on) if i.metaObject().className().startswith("Focus")]
            assert outline or on.inherits("QQuickTextInput"), on.metaObject().className()
        assert len(seen) >= least, page


def test_escape_goes_back_to_the_main_page(shown):
    from PySide6.QtCore import Qt

    shown.turn_to("settings")
    shown.key(Qt.Key_Escape)
    shown.wait(lambda: shown.says("Baking"))
    shown.key(Qt.Key_Tab, held=Qt.ControlModifier)
    shown.wait(lambda: shown.says("Autopilot"))


# Where the window is


def drag(shown, by):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QCursor
    from PySide6.QtTest import QTest

    grip = QPoint(8, 60)
    QCursor.setPos(shown.window.position() + grip)
    QTest.mousePress(shown.window, Qt.LeftButton, pos=grip)
    for part in (0.3, 1):
        QCursor.setPos(shown.window.position() + grip + QPoint(*by) * part)
        QTest.mouseMove(shown.window, grip + QPoint(2, 2))
    QTest.mouseRelease(shown.window, Qt.LeftButton, pos=grip)
    shown.rest()


def test_dragging_is_remembered(shown, bot):
    drag(shown, (-300, 100))
    shown.wait(lambda: bot.settings.hud_x >= 0)
    assert (bot.settings.hud_x, bot.settings.hud_y) == shown.window.position().toTuple()


def test_a_place_on_a_screen_to_the_left_is_remembered_too(shown, bot):
    drag(shown, (-1300, 50))
    x = shown.window.x()
    assert x < -300
    shown.wait(lambda: bot.settings.hud_x == 100_000 + x)
    shown.window.setPosition(5, 5)
    shown.place.fit()
    assert shown.window.x() == x


def test_comes_back_when_its_screen_is_gone(shown, bot):
    bot.settings.change({"hud_x": 5000, "hud_y": 100})  # where a third screen used to be
    main = shown.app.primaryScreen().geometry()
    shown.wait(lambda: shown.place.saved == (5000, 100))
    shown.rest()
    assert main.contains(shown.window.geometry())
    assert (bot.settings.hud_x, bot.settings.hud_y) == (5000, 100)  # still remembered, for when it returns


def test_stays_on_the_screen_when_it_grows(shown, bot):
    bot.settings.change({"hud_x": 300, "hud_y": 880})
    shown.rest()
    bot.settings.change({"hud_scale": 1.3})
    shown.wait(lambda: shown.window.width() == 424)
    shown.rest()
    assert shown.app.primaryScreen().geometry().contains(shown.window.geometry())


# What only Windows and Mac have. Stand-ins for their system calls check at least what is asked of them.


def test_stays_hidden_until_its_second_frame(app, monkeypatch):
    from PySide6.QtQuick import QQuickWindow

    from cookie_clicker_automation_v1 import window_hud

    seen = []
    monkeypatch.setattr(window_hud, "show_native", lambda window, shown: seen.append(shown))
    window = QQuickWindow()
    curtain = window_hud.Curtain(window)
    window.visibleChanged.emit(True)
    curtain.drawn()
    assert seen == [False]
    curtain.drawn()
    curtain.drawn()
    assert seen == [False, True]
    window.visibleChanged.emit(True)  # hidden once and shown again
    curtain.patience.timeout.emit()  # nothing gets drawn, so it doesn't wait for ever
    assert seen == [False, True, False, True]


def test_windows_hides_it_from_view_and_not_from_drawing(monkeypatch):
    import ctypes
    from types import SimpleNamespace

    from cookie_clicker_automation_v1 import window_hud

    calls = []

    def set_attribute(handle, number, value, size):
        calls.append((handle.value, number, ctypes.cast(value, ctypes.POINTER(ctypes.c_int))[0], size))

    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(dwmapi=SimpleNamespace(DwmSetWindowAttribute=set_attribute)), raising=False)
    monkeypatch.setattr(window_hud.sys, "platform", "win32")
    window = SimpleNamespace(winId=lambda: 77)
    window_hud.show_native(window, False)
    window_hud.show_native(window, True)
    assert calls == [(77, 13, 1, 4), (77, 13, 0, 4)]


def test_mac_puts_the_panel_above_full_screen_games(monkeypatch):
    import ctypes
    from types import SimpleNamespace

    from cookie_clicker_automation_v1 import window_hud

    asked = []
    answers = {"window": 5, "isKindOfClass:": True, "sharedApplication": 6, "styleMask": 0b1, "collectionBehavior": 0b1000_0010}

    class Call:
        def __init__(self, *_):
            pass

        def __call__(self, who, what, *values):
            asked.append((who, what, *values))
            return answers.get(what)

    class Library:
        def __init__(self, path):
            assert path == "/usr/lib/libobjc.A.dylib"
            self.sel_registerName = lambda name: name.decode()
            self.objc_getClass = lambda name: name.decode()

    monkeypatch.setattr(ctypes, "CDLL", Library)
    monkeypatch.setattr(ctypes, "CFUNCTYPE", lambda *_: Call)
    monkeypatch.setattr(window_hud, "QGuiApplication", SimpleNamespace(platformName=lambda: "cocoa"))
    window_hud.above_games(SimpleNamespace(winId=lambda: 4))
    assert (4, "window") in asked and (6, "setActivationPolicy:", 1) in asked
    assert (5, "setStyleMask:", 0b1000_0001) in asked  # a panel that doesn't activate us
    assert (5, "setCollectionBehavior:", 0b1_0000_0001) in asked  # in every space, also beside full screens
    assert (5, "setHidesOnDeactivate:", False) in asked and (5, "setLevel:", 1000) in asked


@pytest.mark.parametrize(("system", "program"), [("darwin", "osascript"), ("linux", "notify-send")])
def test_alert_texts_are_never_part_of_a_command(app, monkeypatch, system, program):
    from PySide6.QtGui import QIcon

    from cookie_clicker_automation_v1 import window_hud

    commands = []
    monkeypatch.setattr(window_hud.sys, "platform", system)
    monkeypatch.setattr(window_hud.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(window_hud.subprocess, "Popen", lambda command, **_: commands.append(command))
    text = '"; rm -rf ~ $(boom)'
    window_hud.Tray(window_hud.Host(None), window_hud.Place(), QIcon()).alert(text)
    (command,) = commands
    assert command[0] == f"/bin/{program}" and command[-1] == text
    assert not any("boom" in part for part in command[:-1])


# Starting it


def run_window_hud(path, **more):
    env = os.environ | {"QT_QPA_PLATFORM": "offscreen", "COOKIE_HUD_SOCKET": str(path), "COOKIE_HUD_ART": "",
                        "COOKIE_HUD_DESKTOP": json.dumps(None)} | more
    return subprocess.Popen([sys.executable, "-m", "cookie_clicker_automation_v1.window_hud"], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def test_the_program_runs_and_quits_with_the_bot(bot):
    process = run_window_hud(bot.link.path)
    try:
        time.sleep(2)
        assert process.poll() is None
        bot.link.stop()
        said, _ = process.communicate(timeout=15)
    finally:
        process.kill()
    assert (process.returncode, [line for line in said.splitlines() if NOISE not in line]) == (0, [])


@pytest.fixture
def bare_desktop(monkeypatch):
    for name in ("HYPRLAND_INSTANCE_SIGNATURE", "XDG_CURRENT_DESKTOP", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(hud.sys, "platform", "linux")
    monkeypatch.setattr(hud.shutil, "which", lambda name: f"/bin/{name}")
    return monkeypatch


def test_picks_the_right_host(bare_desktop):
    assert hud.hud_command()[1:] == ["-m", "cookie_clicker_automation_v1.window_hud"]
    bare_desktop.setenv("WAYLAND_DISPLAY", "wayland-1")
    bare_desktop.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    assert hud.hud_command()[1] == "-m"
    bare_desktop.setenv("XDG_CURRENT_DESKTOP", "Hyprland")
    assert hud.hud_command()[0] == "/bin/quickshell"
    bare_desktop.setattr(hud.shutil, "which", lambda name: None)
    assert hud.hud_command()[1] == "-m"
    bare_desktop.setattr(hud, "has_pyside", lambda: False)
    assert hud.hud_command() is None and hud.start_hud("/tmp") is None


def test_game_on_screen_is_unknown_without_hyprland(bare_desktop):
    bare_desktop.setattr(hud.shutil, "which", lambda name: None)
    assert hud.game_on_screen() is None
    bare_desktop.setattr(hud.sys, "platform", "win32")
    assert hud.game_on_screen() is None


# Readability. This draws the real panel with the real shader, without showing a window, and measures
# every line of text and every sign against what is under it.


@pytest.fixture(scope="module")
def measured():
    env = os.environ | {"QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "rhi"}
    if sys.platform == "linux":
        env["QSG_RHI_BACKEND"] = "opengl"
    done = subprocess.run([sys.executable, __file__], check=False, env=env, capture_output=True, text=True, timeout=120)
    if done.returncode == 77:
        pytest.skip("nothing here can run shaders")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_letters_can_be_read_over_anything(measured):
    """At least 4.5 to 1 for text and 3 to 1 for signs, in every theme, with the tint at 0 and at its default."""
    assert len(measured["worst"]) >= 80  # every page in every theme
    weak = [f"{w['ratio']:.2f} for {w['what']!r}: {w['where']}" for w in measured["worst"]
            if w["ratio"] < (4.5 if w["kind"] == "text" else 3)]
    assert weak == []


def test_glass_stays_as_clear_as_the_slider_says_where_it_can(measured):
    """Only what is too bright gets more tint, or too dark for dark letters."""
    for look in measured["clear"]:
        assert look["seen"] == pytest.approx(look["plain"], abs=0.02), look


SCENE = b"""
import QtQuick
import "../ui"
Window {
    id: window
    property color behind
    property bool seen
    property real thickness: Look.thickness
    property color tint: Look.now.tint
    property bool shaders: Look.shaders
    color: "transparent"
    width: Math.ceil(panel.width)
    height: Math.ceil(panel.height)
    onSeenChanged: Look.seesGame = seen
    function hear(line) { Bot.receive(line); }
    function show(page, tier) { Stage.go(page); Stage.tier = tier; }
    function ask() { Stage.ask("Play blatant on your real game?", "Play for real", () => {}, true); }
    function hush() { Stage.reply(false); }
    function raise(text) { Stage.raise(text); }
    function putAway() { Stage.putAway(); }
    Panel {
        id: panel
        shadow: false
        morphs: false
        Rectangle { width: 3000; height: 3000; color: window.behind; visible: window.seen }
    }
}
"""
PAGES = {"main": {}, "suite": {}, "insight": {}, "session": {}, "settings": {}, "blatant": {"blatant": True},
         "question": {"blatant": True}, "alert": {"blatant": True}, "compact": {"blatant": False, "hud_compact": True}}


def linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def contrast(a, b):
    a, b = sorted((0.2126 * linear(c[0]) + 0.7152 * linear(c[1]) + 0.0722 * linear(c[2]) for c in (a, b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


class Measuring:
    def __init__(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickWindow
        from PySide6.QtWidgets import QApplication

        self.app = QApplication([])
        QQuickWindow.setDefaultAlphaBuffer(True)
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.component.setData(SCENE, QUrl.fromLocalFile(str(UI.parent / "window/Measuring.qml")))
        self.window = self.component.create()
        self.bot = FakeBot(Path(tempfile.mkdtemp()))
        self.values = asdict(Values())
        self.call("hear", json.dumps({"catalogue": self.bot.catalogue}))

    def call(self, name, *values):
        from PySide6.QtCore import Q_ARG, QMetaObject

        QMetaObject.invokeMethod(self.window, name, *(Q_ARG("QVariant", v) for v in values))

    def tell(self, **settings):
        self.values |= settings
        blatant = self.values["blatant"]
        suite = self.bot.news["suite"] | {"blatant": blatant, "sandbox": blatant}
        self.call("hear", json.dumps(self.bot.news | {"suite": suite, "settings": self.values}))

    def rest(self, seconds=0.0):
        end = time.monotonic() + seconds
        while True:
            self.app.processEvents()
            if time.monotonic() >= end:
                return
            time.sleep(0.004)

    def picture(self):
        image = self.window.grabWindow()
        self.rest()
        return image

    def letters(self, item=None, seen=1.0, view=None, asking=None):
        """(item, kind, box) for all text and signs in full view. While a question is open, only its own."""
        from PySide6.QtCore import QRectF

        item = item or self.window.contentItem()
        if not item.isVisible():
            return
        name, box = item.metaObject().className(), item.mapRectToScene(QRectF(0, 0, item.width(), item.height()))
        seen *= item.opacity()
        if name.startswith("Ask"):
            asking = True
        if name == "QQuickFlickable":  # its ends fade out on purpose
            up = item.property("contentY")
            more = item.property("contentHeight") - item.height() - up
            view = box.adjusted(0, 20 if up > 1 else 0, 0, -20 if more > 1 else 0)
        kind = "text" if item.inherits("QQuickText") and item.property("text") else "sign" if name.startswith("Glyph") else None
        if kind and seen > 0.95 and (asking or not self.values.get("asking")):  # what can't be used is dim on purpose
            if kind == "text":
                box = item.mapRectToScene(QRectF(0, 0, min(item.property("contentWidth"), item.width()), item.height()))
            if view is None or view.contains(box):
                yield item, kind, box
        for child in item.childItems():
            yield from self.letters(child, seen, view, asking)

    def weakest(self, behind):
        """For text and for signs, the lowest contrast with anything under them, and where."""
        letters = list(self.letters())
        for item, _, _ in letters:
            item.setOpacity(0)
        image = self.picture()
        for item, _, _ in letters:
            item.setOpacity(1)
        found = {}
        for item, kind, box in letters:
            ink = item.property("color").getRgbF()[:3]
            for i in range(45):
                x, y = box.left() + box.width() * (i % 9 + 0.5) / 9, box.top() + box.height() * (0.2 + 0.15 * (i // 9))
                *colour, a = image.pixelColor(int(x), int(y)).getRgbF()
                ratio = contrast(ink, [c * a + behind * (1 - a) for c in colour])
                if ratio < found.get(kind, (99,))[0]:
                    found[kind] = ratio, item.property("text") or item.property("name")
        return found

    def run(self):
        from PySide6.QtGui import QColor

        worst, clear = {}, []
        for page, settings in PAGES.items():
            self.tell(**settings)
            self.call("show", {"question": "main", "blatant": "suite", "alert": "insight", "compact": "main"}.get(page, page),
                      "blatant" if page == "blatant" else "autopilot")
            if page == "question":
                self.call("ask")
            if page == "alert":
                self.call("raise", "Ascending in 2 minutes: the gain you asked for. Press Stop to stay")
            self.values["asking"] = page == "question"
            for _ in range(2):  # the first picture lays things out, the second has them at rest
                self.rest(0.3)
                self.picture()
            for sees in (True, False):
                self.window.setProperty("seen", sees)
                for theme in ("smoke", "clear", "frost", "honey", "desktop"):
                    for tint in (0.0, 0.4):
                        self.tell(hud_theme=theme, hud_tint=tint)
                        for behind in (1.0, 0.5, 0.0):
                            self.window.setProperty("behind", QColor.fromRgbF(behind, behind, behind))
                            for kind, (ratio, what) in self.weakest(behind).items():
                                where = f"{page} in {theme}, over {'the game' if sees else 'the desktop'} at {behind}, tint {tint}"
                                if ratio < worst.get((page, theme, kind), {"ratio": 99})["ratio"]:
                                    worst[page, theme, kind] = {"ratio": ratio, "what": what, "where": where, "kind": kind}
                            if page == "main" and sees and behind == (1.0 if theme == "frost" else 0.0):
                                clear.append(self.compare(theme, tint, behind))
            if page == "question":
                self.call("hush")
            if page == "alert":
                self.call("putAway")
        return {"worst": list(worst.values()), "clear": clear}

    def compare(self, theme, tint, behind):
        """The glass in an empty spot near its foot, and what tint alone would give there."""
        part, colour = self.window.property("thickness"), self.window.property("tint").greenF()
        seen = self.picture().pixelColor(14, self.window.height() - 90).greenF()
        plain = behind * (1 - part) + colour * part
        light = 0.05 * (90 / self.window.height()) * {"clear": 1.15, "frost": 1.2, "honey": 1.1}.get(theme, 1)
        return {"theme": theme, "tint": tint, "seen": seen, "plain": plain * (1 - light) + light}


if __name__ == "__main__":
    from PySide6.QtCore import qInstallMessageHandler

    qInstallMessageHandler(lambda *_: None)
    measuring = Measuring()
    measuring.tell()
    if measuring.picture().width() == 0 or not measuring.window.property("shaders"):
        sys.exit(77)
    print(json.dumps(measuring.run()))
