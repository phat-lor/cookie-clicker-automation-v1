"""Paste the game's art onto a game-sized background and check it gets found."""

import importlib.util
import random
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from cookie_clicker_automation_v1.art import find_art
from cookie_clicker_automation_v1.vision import Vision, transform


@pytest.fixture(scope="module")
def vision():
    return Vision(find_art())


def paste(image, art, x, y, scale, angle, opacity=1.0):
    pad = 40
    art = cv2.copyMakeBorder(art, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    h, w = art.shape[:2]
    turn = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    art = cv2.warpAffine(art, turn, (w, h)).astype(np.float32)
    left, top = round(x - w / 2), round(y - h / 2)
    x0, y0 = max(0, left), max(0, top)
    x1, y1 = min(image.shape[1], left + w), min(image.shape[0], top + h)
    art = art[y0 - top : y1 - top, x0 - left : x1 - left]
    alpha = art[:, :, 3:] / 255 * opacity
    image[y0:y1, x0:x1] = image[y0:y1, x0:x1] * (1 - alpha) + art[:, :, :3] * alpha


def background(rng):
    noise = rng.integers(0, 90, (22, 18, 3), dtype=np.uint8)
    return cv2.resize(noise, (1132, 1382), interpolation=cv2.INTER_CUBIC)


def test_empty_background_has_no_targets(vision):
    assert vision.shimmers(background(np.random.default_rng(1))) == []


@pytest.mark.parametrize("kind,scales,tilt", [
    ("golden cookie", (0.8, 1.2), 27), ("wrath cookie", (0.8, 1.2), 27), ("reindeer", (0.9, 1.1), 10),
])
def test_finds_each_kind(vision, kind, scales, tilt):
    random.seed(kind)
    rng = np.random.default_rng(2)
    found = 0
    for _ in range(15):
        image = background(rng)
        x, y = random.randint(110, 720), random.randint(130, 1200)
        paste(image, vision.art[kind], x, y, random.uniform(*scales), random.uniform(-tilt, tilt), 0.95)
        targets = vision.shimmers(image)
        assert all(t.kind == kind for t in targets)
        found += any(abs(t.x - x) < 20 and abs(t.y - y) < 20 for t in targets)
    assert found >= 14


def test_tiny_art_keeps_a_usable_mask(vision):
    _, mask = transform(vision.art["golden cookie"], 0.2)
    assert mask.sum() > 50


def test_big_numbers_do_not_hide_the_big_cookie(vision):
    """Late in the game every click shows a number nearly as wide as the cookie."""
    image = background(np.random.default_rng(4))
    paste(image, vision.big_cookies[0], 300, 560, 264 / 512, 0)
    for line in range(9):
        cv2.putText(image, "+186.063 million", (205, 460 + line * 14), cv2.FONT_HERSHEY_DUPLEX, 0.72, (255, 255, 255), 2)
    found = vision.big_cookie(image)
    assert found and found[0].score > 0.75 and abs(found[0].x - 300) < 8 and abs(found[0].y - 560) < 8
    image[400:720, 140:460] = background(np.random.default_rng(5))[400:720, 140:460]
    assert vision.big_cookie(image) is None


def test_a_second_look_at_the_big_cookie_is_quick_and_just_as_strict(vision):
    vision.big = None
    image = cv2.resize(background(np.random.default_rng(6)), (3412, 1382))
    paste(image, vision.big_cookies[0], 512, 552, 264 / 512, 0)
    first = vision.big_cookie(image)
    begin = time.perf_counter()
    again = vision.big_cookie(image)
    assert time.perf_counter() - begin < 0.05
    assert first and again and abs(again[0].x - 512) < 5 and abs(again[0].y - 552) < 5 and again[1] == first[1]
    elsewhere = cv2.resize(background(np.random.default_rng(6)), (3412, 1382))
    paste(elsewhere, vision.big_cookies[0], 900, 500, 264 / 512, 0)  # the game moved it, for a wider column perhaps
    moved = vision.big_cookie(elsewhere)
    assert moved and abs(moved[0].x - 900) < 8 and abs(moved[0].y - 500) < 8


def test_a_search_in_parts_misses_nothing_at_the_seams(vision):
    empty = cv2.resize(background(np.random.default_rng(7)), (3412, 1382))
    field = 3412 - 260
    for seam in (field // 4, field // 2, field * 3 // 4):
        for beside in (-60, -20, 0, 20, 60):
            image = empty.copy()
            paste(image, vision.art["golden cookie"], seam + beside, 640, 1.0, 5)
            found = [t for part in range(4) for t in vision.shimmers(image, kinds=("golden cookie",), part=part, parts=4)]
            assert any(abs(t.x - seam - beside) < 20 and abs(t.y - 640) < 20 for t in found), (seam, beside)


@pytest.mark.parametrize("width,height", [(1132, 1382), (3412, 1383), (401, 77)])
def test_a_picture_in_strips_is_the_whole_picture(width, height):
    if not importlib.util.find_spec("Xlib"):
        pytest.skip("needs python-xlib")
    from cookie_clicker_automation_v1.window import GameWindow

    real = np.random.default_rng(8).integers(0, 255, (height, width, 4), np.uint8)
    asked = []

    def get_image(x, y, w, h, *_):
        asked.append(w * h * 4)
        return SimpleNamespace(data=real[y : y + h, x : x + w].tobytes())

    game = GameWindow.__new__(GameWindow)
    game.window = SimpleNamespace(get_geometry=lambda: SimpleNamespace(width=width, height=height), get_image=get_image)
    assert np.array_equal(game.capture(), real[:, :, :3]) and max(asked) <= 2_400_000 and sum(asked) == real.size
    game.window.get_image = lambda *_: SimpleNamespace(data=b"")  # it closed half-way
    assert game.capture() is None and game.window is None
