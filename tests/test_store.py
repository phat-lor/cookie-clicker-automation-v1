"""Read pictures of the store column.

The first four pictures come from the running game. The rest were drawn in a
browser with the game's own stylesheet and art, for states the save wasn't in.
"""

import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from cookie_clicker_automation_v1.store import read_store

DATA = Path(__file__).parent / "data"


def picture(name):
    image = cv2.imread(str(DATA / f"store_{name}.png"))
    assert image is not None
    return image


def affordable(items):
    assert [item.index for item in items] == list(range(len(items)))
    return "".join("Y" if item.affordable else "n" for item in items)


@pytest.mark.parametrize(
    "name, buildings, upgrades, buying, amount",
    [
        ("one_affordable", "Ynnnnn", "nnnnn", True, 1),
        ("three_affordable", "YYYnnn", "nnnnn", True, 1),
        ("upgrades_open", "YYYnnnn", "n" * 16, True, 1),
        ("lit_upgrade", "YYYYnnn", "Ynnnn", True, 1),
        ("ten", "YYnnnn", "YYnnn", True, 10),
        ("selling", "YYYnnn", "YYnnn", False, 1),
        ("every_section", "Ynn", "YYYY" + "n" * 9, True, 1),
        ("selling_mouse_on_buy", "Yn", "YYnnn", None, 1),
    ],
)
def test_reads_picture(name, buildings, upgrades, buying, amount):
    store = read_store(picture(name))
    assert affordable(store.buildings) == buildings
    assert affordable(store.upgrades) == upgrades
    assert (store.buying, store.amount) == (buying, amount)


def test_click_points():
    store = read_store(picture("one_affordable"))
    assert [(b.x, b.y) for b in store.buildings] == [(150, 200 + 64 * i) for i in range(6)]
    assert [(u.x, u.y) for u in store.upgrades] == [(30 + 60 * i, 90) for i in range(5)]
    assert (store.buy_button, store.one_button) == ((30, 144), (90, 152))


def test_click_points_follow_an_open_upgrade_section():
    store = read_store(picture("upgrades_open"))
    assert (store.upgrades[15].x, store.upgrades[15].y) == (30, 270)
    assert (store.buildings[0].y, store.buy_button[1]) == (380, 324)


def test_switches_research_and_vault_are_left_out():
    store = read_store(picture("every_section"))
    assert (store.upgrades[0].x, store.upgrades[0].y) == (30, 310)


def test_reads_the_right_edge_of_a_wide_window():
    column = picture("lit_upgrade")
    window = np.zeros((1400, 2000, 3), np.uint8)
    window[: len(column), -column.shape[1] :] = column
    store = read_store(window)
    assert affordable(store.buildings) == "YYYYnnn"
    assert store.buildings[0].x == 2000 - 317 + 150


def test_labels_alone_do_not_prove_buy_mode():
    image = picture("selling")
    image[136:168] = picture("ten")[136:168]
    assert read_store(image).buying is None


@pytest.mark.parametrize("damage", ["dimmed", "scrolled", "cut off", "blank", "tiny"])
def test_unreadable_store_is_none(damage):
    image = picture("three_affordable")
    image = {
        "dimmed": image // 2,
        "scrolled": image[70:],
        "cut off": image[:200],
        "blank": np.zeros_like(image),
        "tiny": image[:10, :10],
    }[damage]
    assert read_store(image) is None


def test_is_quick():
    window = np.zeros((1382, 1146, 3), np.uint8)
    column = picture("lit_upgrade")
    window[: len(column), -column.shape[1] :] = column
    read_store(window)
    started = time.perf_counter()
    for _ in range(10):
        read_store(window)
    assert (time.perf_counter() - started) / 10 < 0.05
